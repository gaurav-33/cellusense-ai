# Deployment Guide (VPS Backend without Docker + Vercel Frontend)

## 1. Backend on VPS (No Docker)
1. Install Python 3.11+ and `rsync` on your VPS (`sudo apt update && sudo apt install -y python3-venv python3-pip rsync curl`).
2. Create the app directory:
   ```bash
   sudo mkdir -p /opt/cellusense/backend
   sudo chown -R $USER:$USER /opt/cellusense
   ```
3. Install the systemd unit from `deploy/cellusense-backend.service`:
   ```bash
   sudo cp deploy/cellusense-backend.service /etc/systemd/system/cellusense-backend.service
   sudo systemctl daemon-reload
   sudo systemctl enable cellusense-backend
   ```
4. Allow the deploy user to restart the service without a password (`sudo visudo`):
   ```text
   YOUR_VPS_USER ALL=(ALL) NOPASSWD: /bin/systemctl restart cellusense-backend
   ```
5. Put Nginx/Caddy in front of `127.0.0.1:5000` with HTTPS so Vercel can reach it securely.

## 2. GitHub Actions CI/CD Secrets (Backend Only)
Add these repository secrets in **GitHub → Settings → Secrets and variables → Actions**:
- `VPS_HOST` — VPS IP or domain
- `VPS_USER` — SSH username
- `VPS_SSH_KEY` — Private SSH key for deployment
- `VPS_PORT` — SSH port (defaults to `22`)
- `VPS_APP_DIR` — e.g. `/opt/cellusense`

Pushing changes under `backend/` to `main` automatically runs `pytest` and deploys to your VPS.

## 3. Frontend on Vercel (Backend URL Hidden from Browser/DevTools)
1. Set **Root Directory** in Vercel to `frontend`.
2. Add a **server-only** environment variable in Vercel:
   - `BACKEND_URL` = `https://your-vps-backend.example.com` (do **NOT** prefix with `VITE_`).
3. Deploy. All frontend calls go to `/api/...` on Vercel, and `frontend/api/[...path].ts` proxies them server-side to `BACKEND_URL` — so the VPS URL never appears in the browser bundle or DevTools Network tab.
