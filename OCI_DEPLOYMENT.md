# Oracle Cloud Always Free Deployment

This guide deploys RAAD AI on one Oracle Cloud Infrastructure (OCI) Always Free Ampere A1 VM.
It uses the repository's existing Docker Compose stack: FastAPI, PostgreSQL, Redis, Qdrant, and Celery.
It does not require Render. OCI account approval and VM capacity are not guaranteed.

## 1. Create the free VM

1. Create one OCI Free Tier account and choose a home region with available capacity.
2. Create an Ubuntu ARM (aarch64) VM using the **Always Free Eligible** Ampere A1 shape.
3. Allocate no more than **2 OCPUs and 12 GB RAM total**. A single VM with 2 OCPUs and 12 GB RAM is the simplest layout.
4. Use an Always Free boot volume and confirm the resource is marked **Always Free** before creating it.
5. Assign a public IPv4 address. Save the public IP and the SSH private key securely.
6. In the VM's network security rules, allow inbound TCP 22 only from your own IP where possible, and TCP 80 and 443 from the internet. Do not expose 5432, 6379, 6333, or 8000 publicly.

OCI may report that the selected region has no host capacity. If so, try another availability domain if available, or wait; do not create a paid resource.

## 2. Install Docker on Ubuntu

SSH into the VM, then run:

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl git
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
```

## 3. Get the project

```bash
git clone https://github.com/raad313raad313-prog/RAAD-AI.git
cd RAAD-AI
cp .env.example .env
```

## 4. Set secrets

Generate strong random secrets:

```bash
openssl rand -hex 32
openssl rand -hex 32
openssl rand -hex 32
```

Edit `.env` and set at least:

- `APP_NAME=RAAD AI`
- `APP_ENV=production`
- `POSTGRES_PASSWORD` — a strong unique password
- `REDIS_PASSWORD` — a strong unique password
- `QDRANT_API_KEY` — a strong unique key
- `JWT_SECRET_KEY` — one generated secret, at least 32 characters
- `PROVIDER_ENCRYPTION_KEY` — a separate generated secret
- `OPENROUTER_API_KEY` — required for OpenRouter-powered AI features
- `CORS_ORIGINS` — the exact public HTTPS origin of the RAAD AI site
- `PUBLIC_URL` — the exact public HTTPS URL

Never commit `.env`, paste secrets into GitHub issues, or send them in chat. Keep a secure offline backup of the secrets and database backups.

Check the application's configuration documentation for optional provider, mail, voice, and image settings before enabling those features.

## 5. Start the stack

```bash
sudo docker compose config
sudo docker compose up -d --build
sudo docker compose ps
sudo docker compose logs --tail=100 web
```

The first build can take a while because the Docker image installs OCR, media, and browser dependencies. The web container runs Alembic migrations during startup. Confirm all services are healthy before using the app.

Test locally on the VM:

```bash
curl -fsS http://127.0.0.1:8000/health
```

## 6. Add HTTPS

Point a domain's A record to the VM's public IP. Install Caddy on the Ubuntu host, then create `/etc/caddy/Caddyfile`:

```caddy
your-domain.example {
    reverse_proxy 127.0.0.1:8000
}
```

Replace the example hostname with your real domain, then run:

```bash
sudo systemctl reload caddy
```

Keep ports 80 and 443 open. Restrict SSH to your IP. Ensure port 8000 is blocked by the OCI network security rules and the VM firewall so users reach the app through HTTPS only.

## 7. Updates and backups

To update after a tested GitHub change:

```bash
git pull --ff-only
sudo docker compose up -d --build
sudo docker compose ps
sudo docker compose logs --tail=100 web worker
```

Back up PostgreSQL before upgrades and keep encrypted off-server copies. A VM or disk snapshot alone is not a complete backup strategy. Test restore procedures before storing important user data.

## Important free-tier and production notes

- OCI Always Free compute is limited to the eligible home-region resources. Verify the **Always Free** label before creating each resource.
- OCI may reclaim idle Always Free compute instances under its published idle-instance policy.
- Always Free capacity can be unavailable in a region.
- Free Tier has no production SLA or included Oracle Support.
- The free VM is suitable for an initial controlled deployment, not a promise of global-scale capacity.
- Do not enable paid resources or upgrade the account without the owner's explicit approval.
- Validate ARM compatibility and run the full test suite on the actual VM before opening public registration.
