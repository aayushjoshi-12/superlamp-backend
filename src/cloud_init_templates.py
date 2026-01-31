"""
Hardcoded cloud-init templates for CPU and GPU droplets.
These templates are injected as user_data when creating droplets.
"""
import base64

# Shared runner script (privacy-safe log streaming; BACKEND_URL and JOB_ID are replaced at generation)
RUNNER_SCRIPT_CONTENT = r'''#!/usr/bin/env bash
# Ephemeral Job Runner (privacy-safe) - log streaming
set -euo pipefail

BACKEND_URL="{BACKEND_URL}"
JOB_ID="{JOB_ID}"

STREAM_LOGS=true
MAX_STARTUP_LINES=50
NETWORK_WAIT_SECONDS=10

log() {
  local msg="[runner] $1"
  if [ "$STREAM_LOGS" = "true" ]; then
    curl -s -X POST "$BACKEND_URL/jobs/$JOB_ID/logs" -H "Content-Type: application/json" -d "$(jq -nc --arg l "$msg" '{line: $l}')" > /dev/null || true
  fi
  echo "$msg"
}

stream_log() {
  while IFS= read -r line; do
    if [ "$STREAM_LOGS" = "true" ]; then
      curl -s -X POST "$BACKEND_URL/jobs/$JOB_ID/logs" -H "Content-Type: application/json" -d "$(jq -nc --arg l "$line" '{line: $l}')" > /dev/null || true
    fi
    echo "$line"
  done
}

fatal() {
  log "fatal error: $1"
  exit 1
}

log "Instance Bootstrapped"
log "waiting for network (${NETWORK_WAIT_SECONDS}s)"
sleep "$NETWORK_WAIT_SECONDS"

# Check if backend is reachable from this droplet (required for log streaming to UI)
LOG_CHECK_HTTP=$(curl -sS -o /dev/null -w "%{http_code}" -X POST -m 15 "$BACKEND_URL/jobs/$JOB_ID/logs" \
  -H "Content-Type: application/json" -d '{"line":"[runner] connectivity check"}' 2>/dev/null) || echo "000"
if [ "$LOG_CHECK_HTTP" != "200" ]; then
  echo "[runner] WARNING: Backend unreachable (HTTP $LOG_CHECK_HTTP). Set NEXTJS_API_URL to a URL reachable from the internet (e.g. deployed app or public tunnel)."
fi

# Sample logs to verify SSE stream (remove or reduce in production)
# log "SSE test: stream connected"
# log "SSE test: line 2"
# log "SSE test: line 3"

# Resolve name to droplet ID (actual job id) so config and logs use numeric id.
# If resolve fails (404, HTML, network), keep JOB_ID as name; config/logs APIs accept name too.
RESOLVED=$(curl -sS -L "$BACKEND_URL/jobs/resolve?name=$JOB_ID" 2>/dev/null) || true
if [ -n "$RESOLVED" ] && echo "$RESOLVED" | grep -q '^{'; then
  NEW_ID=$(echo "$RESOLVED" | jq -r '.jobId // empty' 2>/dev/null) || true
  if [ -n "$NEW_ID" ] && [ "$NEW_ID" != "null" ] && [[ "$NEW_ID" =~ ^[0-9]+$ ]]; then
    JOB_ID="$NEW_ID"
    # log "resolved job id: $JOB_ID"
  else
    log "using job id by name: $JOB_ID"
  fi
else
  log "using job id by name: $JOB_ID"
fi

log "fetching workload script from config"
WORKLOAD_SCRIPT=$(curl -sS -L "$BACKEND_URL/jobs/$JOB_ID/config" 2>/dev/null) || true
if [ -z "$WORKLOAD_SCRIPT" ] || ! echo "$WORKLOAD_SCRIPT" | grep -q '#!/usr/bin/env bash'; then
  fatal "failed to fetch workload script from config (check network or backend)"
fi

log "executing workload script"
export BACKEND_URL JOB_ID STREAM_LOGS MAX_STARTUP_LINES
echo "$WORKLOAD_SCRIPT" | bash
exit $?
'''

CPU_CLOUD_INIT_TEMPLATE = """#cloud-config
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
    encoding: b64
    content: {RUNNER_SCRIPT_B64}

runcmd:
  - curl -fsSL https://get.docker.com | sh
  - bash /opt/runner/runner.sh
"""

GPU_CLOUD_INIT_TEMPLATE = """#cloud-config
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
    encoding: b64
    content: {RUNNER_SCRIPT_B64}

runcmd:
  - curl -fsSL https://get.docker.com | sh

  - curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit.gpg
  - curl -s -L https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list |
      sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit.gpg] https://#g' |
      tee /etc/apt/sources.list.d/nvidia-container-toolkit.list
  - apt-get update
  - apt-get install -y nvidia-container-toolkit
  - systemctl restart docker

  - bash /opt/runner/runner.sh
"""


def get_cloud_init_template(is_gpu: bool) -> str:
    """
    Get the appropriate cloud-init template based on GPU requirement.
    """
    return GPU_CLOUD_INIT_TEMPLATE if is_gpu else CPU_CLOUD_INIT_TEMPLATE


def generate_user_data(backend_url: str, job_id: str = "1", is_gpu: bool = False) -> str:
    """
    Generate user_data by replacing placeholders in the cloud-init template.
    job_id should be droplet ID (numeric) when known, otherwise droplet name.
    Runner script is base64-encoded so YAML never sees colons/hyphens that break parsing.
    """
    runner = RUNNER_SCRIPT_CONTENT.replace("{BACKEND_URL}", backend_url).replace("{JOB_ID}", str(job_id))
    runner_b64 = base64.b64encode(runner.encode("utf-8")).decode("ascii")
    template = get_cloud_init_template(is_gpu)
    user_data = template.replace("{RUNNER_SCRIPT_B64}", runner_b64)
    return user_data
