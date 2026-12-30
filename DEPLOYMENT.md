
## Background jobs

`render.yaml` defines a Docker web service, a worker and Key Value (Redis). The worker and Redis use paid plans. Give web and worker the same PostgreSQL URL, secrets and AI settings. The web start command runs migrations. Back up the database first.

## Browser automation

See BROWSER_AUTOMATION.md and BROWSER_SECURITY.md. The worker needs Chromium and about 1 GB of memory or more. Optional: `CHROMIUM_PATH`.

## Production checklist
1. Back up (BACKUP_AND_RECOVERY.md). Set `APP_ENV=production`, secrets, `CORS_ORIGINS`, `REDIS_URL`.
2. Terminate HTTPS at a reverse proxy that sets `X-Forwarded-For`; set `TRUSTED_PROXY_HOPS` to the number of proxies,
   forward WebSocket upgrades for `/ws/voice`, and turn off response buffering for `/chat/stream`.
3. `alembic upgrade head` (run by the Procfile and Dockerfile commands). Liveness: `/health`; readiness: `/health/ready`.
4. Schedule `python -m app.maintenance` daily.
