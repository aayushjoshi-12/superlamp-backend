# Log streaming from droplets to the UI

The runner on each droplet sends logs to your Next.js API (`POST /api/jobs/:id/logs`). For logs to appear in the UI, **the droplet must be able to reach your Next.js app from the internet**.

## Why logs don't show when using a dev tunnel

Many dev tunnels (e.g. VS Code Dev Tunnels, `devtunnels.ms`) only accept connections from the machine that opened the tunnel or from the same network. Droplets run in DigitalOcean's datacenter, so requests from the droplet to `https://your-tunnel.inc1.devtunnels.ms` may be **refused or time out**. In that case you'll see logs on the droplet (e.g. in `/var/log/cloud-init-output.log`) but not in the UI or in your Next.js server logs.

When the droplet cannot reach the backend, the runner will print:

```text
[runner] WARNING: Backend unreachable (HTTP 000). Set NEXTJS_API_URL to a URL reachable from the internet ...
```

## How to fix it: use a public URL

Set `NEXTJS_API_URL` (or `NEXT_PUBLIC_API_URL`) in your **Python backend** `.env` to a URL that is reachable from the internet:

1. **Deploy your Next.js app** (e.g. Vercel, Railway, or your own server) and set:
   ```env
   NEXTJS_API_URL=https://your-app.vercel.app
   ```
   (No `/api` suffix needed; the code adds it.)

2. **Use a tunnel that allows public access** (e.g. ngrok with a public URL, or your dev tunnel’s “public”/“anonymous” option if available). Then set:
   ```env
   NEXTJS_API_URL=https://your-public-url.ngrok.io
   ```

3. Restart the Python backend and create a **new** droplet so it gets the updated `user_data` with the new backend URL. Existing droplets keep the old URL.

After switching to a public URL, new droplets will be able to POST logs to your API and you’ll see them in the UI and in Next.js logs (`[POST /api/jobs/:id/logs] from droplet`).
