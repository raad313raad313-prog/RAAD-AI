# Configuration

| Variable | Purpose | Required |
|---|---|---|
| `APP_NAME` | Application title | No |
| `APP_ENV` | Environment; production disables development CORS defaults | No |
| `LOG_LEVEL` | Python logging level | No |
| `OPENROUTER_API_KEY` | OpenRouter provider credential | For AI calls |
| `OPENROUTER_BASE_URL` | OpenRouter API base | No |
| `NVIDIA_API_KEY` | NVIDIA provider credential (legacy integration) | If using NVIDIA |
| `NVIDIA_BASE_URL` | NVIDIA API base | No |
| `DATABASE_URL` | PostgreSQL connection URL | Yes |
| `JWT_SECRET_KEY` | JWT signing secret | Yes for auth |
| `CORS_ORIGINS` | Comma-separated exact browser origins | Production |

Never commit `.env`, keys, tokens, or passwords. Keep secrets outside the repository. In free-only mode, do not add paid provider keys; see FREE_ONLY_MODE.md.

## Background jobs

`REDIS_URL` enables workers; `REDIS_PASSWORD` is used by Compose. Optional: `CELERY_TASK_TIME_LIMIT`, `CELERY_TASK_SOFT_TIME_LIMIT`, `CELERY_MAX_RETRIES`.

## Browser automation

See BROWSER_AUTOMATION.md and BROWSER_SECURITY.md. The worker needs Chromium and about 1 GB of memory or more. Optional: `CHROMIUM_PATH`.

## Production settings
`COOKIE_SECURE` (default true), `REDIS_URL`, `PROVIDER_ENCRYPTION_KEY`, `PREMIUM_DAILY_AI_LIMIT`,
`MAX_REQUEST_BYTES` (default 16777216), `AGENT_JOB_TIMEOUT` (default 840). Unsafe production settings are logged at startup.
