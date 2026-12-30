# RAAD AI — hardened and extended build

RAAD AI is a Pashto-first, RTL conversational AI web app using FastAPI, SQLAlchemy/PostgreSQL, OpenRouter-compatible models, and a responsive PWA frontend.

## Included capabilities
- User registration/login with Argon2 password hashing and JWT authorization.
- Persisted chat sessions, message history, and user memory endpoints.
- AI chat with streaming, configured model support, and existing web/search/time integrations (provider/model dependent).
- News RSS endpoints and Afghanistan relevance prioritization.
- 12 specialist agents (research, writing, coding, analysis, planning, teaching, translation, critique, creative, business, security, coordination); up to four may be chained in one execution.
- Project/workspace CRUD, scoped to the authenticated account.
- File text extraction for TXT, MD, CSV, PDF, DOCX, XLSX; image attachments are accepted as metadata, while image understanding requires a multimodal chat path/model.
- Optional OpenRouter image generation API and frontend prompt interface; model must support image output and `IMAGE_MODEL` should be configured.
- Browser-native Pashto speech recognition and speech synthesis (availability depends on browser/device).
- Responsive PWA, RTL UI, service worker, manifest, and interactive agent/project/image UI.
- CORS origin allow-list, process-local request throttling, input validation, and security/architecture documentation.

## Run locally
1. Python 3.11 or newer is recommended.
2. Create a virtual environment and install dependencies: `pip install -r requirements.txt`.
3. Copy `.env.example` to `.env` and configure `DATABASE_URL`, a strong `JWT_SECRET_KEY`, and `OPENROUTER_API_KEY`.
4. For deployment set `APP_ENV=production` and configure `CORS_ORIGINS` with exact trusted frontend origins.
5. Start server: `uvicorn app.main:app --host 0.0.0.0 --port 8000`.
6. API documentation: `/docs`; health check: `/health`.

PostgreSQL is the supported production database. Ensure migrations/startup permissions are correct. The rate limiter is process-local; multiple replicas should use a shared Redis-backed limiter. Image generation is optional and requires provider/model support. Speech input support varies across browsers (Chromium-based browsers typically provide it; it may not be available on all devices).

## Test and validation
Run `scripts/validate.sh` after installing dependencies. It runs Python compilation, pytest tests, and JavaScript syntax checks when Node.js is present. A successful static compile does not substitute for deployment integration tests with configured database/provider credentials.

## Deployment
A Render blueprint is included. Configure secrets and environment variables in the deployment dashboard; do not commit `.env`, tokens, API keys, or credentials. See `INSTALLATION.md`, `CONFIGURATION.md`, `API_DOCUMENTATION.md`, `ARCHITECTURE.md`, and `SECURITY.md`.

## Run with Docker
Copy `.env.example` to `.env`, set POSTGRES_PASSWORD, JWT_SECRET_KEY and OPENROUTER_API_KEY, then `docker compose up --build`.
Backup: `docker compose exec db pg_dump -U raad raad > backup.sql`. Migrate: `alembic upgrade head`.
Password reset needs PUBLIC_URL and SMTP_* settings. Another provider: AI_BASE_URL and AI_API_KEY.

## Background jobs

Background jobs: see BACKGROUND_WORKERS.md and DEPLOYMENT.md.

## Browser automation

See BROWSER_AUTOMATION.md and BROWSER_SECURITY.md. The worker needs Chromium and about 1 GB of memory or more. Optional: `CHROMIUM_PATH`.

## Security and sign-in
See [SECURITY.md](SECURITY.md) for cookies, MFA, sessions, email verification and deployment settings.

## Operations
[Deployment](DEPLOYMENT.md) · [Backup](BACKUP_AND_RECOVERY.md) · [Troubleshooting](TROUBLESHOOTING.md) · [Phase 10 report](PHASE10_REPORT.md)
