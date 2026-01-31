**TL;DR**
You “get into the machine” by injecting **cloud-init user_data** at droplet creation. Instead of a Python agent, you run a **shell-based runner**. You maintain **two hardcoded cloud-init + shell runner variants**: one **CPU-only**, one **GPU-only**. The runner fetches job config from your Next.js API, executes predefined setup scripts, runs Docker, and exits. Droplet destruction is still handled by the backend TTL scheduler.

---

Below is the **clean, end-to-end design**, rewritten exactly as you asked: **shell only**, **two hardcoded scripts**, **Next.js control plane**, **no SSH**.

---

## 1. Final architecture (updated)

```
Next.js (API routes)
 ├─ creates droplet (DO API + user_data)
 ├─ stores job + TTL
 ├─ exposes /jobs/:id/config
 ├─ schedules droplet destroy (billing control)
 │
Droplet (Ubuntu CPU/GPU)
 ├─ cloud-init
 ├─ shell runner (runcmd)
 ├─ pulls job config
 ├─ runs predefined setup scripts
 └─ runs docker workload
```

There is **no Python agent** anymore.

---

## 2. Responsibilities split (important)

### Next.js (control plane)

* Decides **CPU vs GPU**
* Resolves Docker image
* Stores job config
* Generates correct `user_data`
* Destroys droplet at TTL

### Droplet (data plane)

* Bootstraps once
* Executes shell runner
* Never decides lifecycle

---

## 3. Job config served by Next.js

Example response from:

`GET /api/jobs/:id/config`

```json
{
  "bootstrap": {
    "scripts": ["base_setup"]
  },
  "runtime": {
    "docker": {
      "image": "pytorch/pytorch:2.1.0-cuda12.1-runtime",
      "command": "python train.py",
      "gpu": true
    }
  }
}
```

This contract is **required** for the shell runner.

---

## 4. Shell runner (shared logic)

This is the **agent replacement**.

### `/opt/runner/runner.sh`

```bash
#!/usr/bin/env bash
set -euo pipefail

BACKEND_URL="https://YOUR_BACKEND_DOMAIN/api"
JOB_ID="JOB_ID"

echo "[runner] waiting for network"
sleep 10

echo "[runner] fetching job config"
CONFIG_JSON=$(curl -fsSL "$BACKEND_URL/jobs/$JOB_ID/config")

echo "[runner] running bootstrap scripts"
echo "$CONFIG_JSON" | jq -r '.bootstrap.scripts[]' | while read -r script; do
  /opt/scripts/"$script".sh
done

IMAGE=$(echo "$CONFIG_JSON" | jq -r '.runtime.docker.image')
COMMAND=$(echo "$CONFIG_JSON" | jq -r '.runtime.docker.command')
GPU=$(echo "$CONFIG_JSON" | jq -r '.runtime.docker.gpu // false')

echo "[runner] pulling image $IMAGE"
docker pull "$IMAGE"

if [ "$GPU" = "true" ]; then
  echo "[runner] running GPU container"
  docker run --rm --gpus all "$IMAGE" $COMMAND
else
  echo "[runner] running CPU container"
  docker run --rm "$IMAGE" $COMMAND
fi

echo "[runner] workload finished"
```

---

## 5. Hardcoded setup scripts (example)

These live on the droplet and are **whitelisted**.

### `/opt/scripts/base_setup.sh`

```bash
#!/usr/bin/env bash
set -e
echo "[setup] base setup complete"
```

You can add more later, but **GenAI never writes these**.

---

## 6. CPU-only cloud-init (hardcoded)

Use this when **droplet has no GPU**.

```yaml
#cloud-config
package_update: true

packages:
  - ca-certificates
  - curl
  - jq

write_files:
  - path: /opt/scripts/base_setup.sh
    permissions: "0755"
    content: |
      #!/usr/bin/env bash
      set -e
      echo "[setup] CPU base setup done"

  - path: /opt/runner/runner.sh
    permissions: "0755"
    content: |
      #!/usr/bin/env bash
      set -euo pipefail

      BACKEND_URL="https://YOUR_BACKEND_DOMAIN/api"
      JOB_ID="JOB_ID"

      sleep 10
      CONFIG_JSON=$(curl -fsSL "$BACKEND_URL/jobs/$JOB_ID/config")

      echo "$CONFIG_JSON" | jq -r '.bootstrap.scripts[]' | while read -r script; do
        /opt/scripts/"$script".sh
      done

      IMAGE=$(echo "$CONFIG_JSON" | jq -r '.runtime.docker.image')
      COMMAND=$(echo "$CONFIG_JSON" | jq -r '.runtime.docker.command')

      docker pull "$IMAGE"
      docker run --rm "$IMAGE" $COMMAND

runcmd:
  - curl -fsSL https://get.docker.com | sh
  - bash /opt/runner/runner.sh
```

---

## 7. GPU-only cloud-init (hardcoded)

Use this **only** for GPU droplets.

```yaml
#cloud-config
package_update: true

packages:
  - ca-certificates
  - curl
  - jq
  - gnupg

write_files:
  - path: /opt/scripts/base_setup.sh
    permissions: "0755"
    content: |
      #!/usr/bin/env bash
      set -e
      echo "[setup] GPU base setup done"

  - path: /opt/runner/runner.sh
    permissions: "0755"
    content: |
      #!/usr/bin/env bash
      set -euo pipefail

      BACKEND_URL="https://YOUR_BACKEND_DOMAIN/api"
      JOB_ID="JOB_ID"

      sleep 10
      CONFIG_JSON=$(curl -fsSL "$BACKEND_URL/jobs/$JOB_ID/config")

      echo "$CONFIG_JSON" | jq -r '.bootstrap.scripts[]' | while read -r script; do
        /opt/scripts/"$script".sh
      done

      IMAGE=$(echo "$CONFIG_JSON" | jq -r '.runtime.docker.image')
      COMMAND=$(echo "$CONFIG_JSON" | jq -r '.runtime.docker.command')

      docker pull "$IMAGE"
      docker run --rm --gpus all "$IMAGE" $COMMAND

runcmd:
  - curl -fsSL https://get.docker.com | sh

  # NVIDIA container runtime
  - curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit.gpg
  - curl -s -L https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list |
      sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit.gpg] https://#g' |
      tee /etc/apt/sources.list.d/nvidia-container-toolkit.list
  - apt-get update
  - apt-get install -y nvidia-container-toolkit
  - systemctl restart docker

  - bash /opt/runner/runner.sh
```

---

## 8. How Next.js chooses CPU vs GPU

In your droplet creation route:

```ts
const userData = isGpuJob
  ? GPU_CLOUD_INIT
  : CPU_CLOUD_INIT;
```

Replace:

* `JOB_ID`
* `BACKEND_URL`

before sending to DigitalOcean.

---

## 9. Lifecycle and billing (unchanged, critical)

* Droplet **never self-destructs**
* Backend TTL scheduler calls:

  ```
  DELETE /v2/droplets/{id}
  ```
* This is the **only billing stop**




updated runner file content having the log streaming

#!/usr/bin/env bash
# ============================================================
# Ephemeral Job Runner (privacy-safe)
# ============================================================
# Responsibilities:
# - Fetch job config
# - Run platform setup
# - Pull Docker image
# - Stream ONLY setup logs
# - Enforce log cutoff
# - Run user workload silently
#
# NO SSH
# NO USER LOG STREAMING
# ============================================================

set -euo pipefail

# ----------------------------
# CONFIG (injected by cloud-init)
# ----------------------------
BACKEND_URL="https://YOUR_BACKEND_DOMAIN/api"
JOB_ID="JOB_ID"

# ----------------------------
# INTERNAL STATE
# ----------------------------
STREAM_LOGS=true
MAX_STARTUP_LINES=50     # hard cap for container startup logs
NETWORK_WAIT_SECONDS=10

# ----------------------------
# FUNCTIONS
# ----------------------------

log() {
  echo "[runner] $1"
}

stream_log() {
  # Streams log lines ONLY while STREAM_LOGS=true
  while IFS= read -r line; do
    if [ "$STREAM_LOGS" = "true" ]; then
      curl -s -X POST \
        "$BACKEND_URL/jobs/$JOB_ID/logs" \
        -H "Content-Type: application/json" \
        -d "$(jq -nc --arg l "$line" '{line: $l}')" \
        > /dev/null || true
    fi
  done
}

fatal() {
  log "fatal error: $1"
  exit 1
}

# ----------------------------
# BOOTSTRAP
# ----------------------------

log "waiting for network (${NETWORK_WAIT_SECONDS}s)"
sleep "$NETWORK_WAIT_SECONDS"

log "fetching job config"
CONFIG_JSON=$(curl -fsSL "$BACKEND_URL/jobs/$JOB_ID/config") \
  || fatal "failed to fetch job config"

# ----------------------------
# PARSE CONFIG
# ----------------------------

IMAGE=$(echo "$CONFIG_JSON" | jq -r '.runtime.docker.image')
COMMAND=$(echo "$CONFIG_JSON" | jq -r '.runtime.docker.command')
GPU=$(echo "$CONFIG_JSON" | jq -r '.runtime.docker.gpu // false')

if [ -z "$IMAGE" ] || [ "$IMAGE" = "null" ]; then
  fatal "docker image missing in config"
fi

if [ -z "$COMMAND" ] || [ "$COMMAND" = "null" ]; then
  fatal "docker command missing in config"
fi

# ----------------------------
# PLATFORM SETUP SCRIPTS
# ----------------------------

log "running platform setup scripts"

echo "$CONFIG_JSON" | jq -r '.bootstrap.scripts[]?' | while read -r script; do
  SCRIPT_PATH="/opt/scripts/${script}.sh"
  if [ -x "$SCRIPT_PATH" ]; then
    log "executing setup script: $script"
    "$SCRIPT_PATH" 2>&1 | stream_log
  else
    fatal "setup script not found or not executable: $SCRIPT_PATH"
  fi
done

# ----------------------------
# DOCKER IMAGE PULL (SAFE TO STREAM)
# ----------------------------

log "pulling docker image: $IMAGE"
docker pull "$IMAGE" 2>&1 | stream_log

# ----------------------------
# CONTAINER STARTUP (LIMITED STREAMING)
# ----------------------------

log "starting container (startup logs only)"

if [ "$GPU" = "true" ]; then
  docker run --rm --gpus all "$IMAGE" $COMMAND 2>&1 \
    | head -n "$MAX_STARTUP_LINES" \
    | stream_log
else
  docker run --rm "$IMAGE" $COMMAND 2>&1 \
    | head -n "$MAX_STARTUP_LINES" \
    | stream_log
fi

# ----------------------------
# HARD PRIVACY CUTOFF
# ----------------------------

log "log streaming disabled (privacy boundary reached)"
STREAM_LOGS=false
export STREAM_LOGS

# ----------------------------
# USER WORKLOAD (SILENT)
# ----------------------------

log "executing user workload silently"

if [ "$GPU" = "true" ]; then
  docker run --rm --gpus all "$IMAGE" $COMMAND > /dev/null 2>&1
else
  docker run --rm "$IMAGE" $COMMAND > /dev/null 2>&1
fi

# ----------------------------
# DONE
# ----------------------------

log "job completed"
exit 0
