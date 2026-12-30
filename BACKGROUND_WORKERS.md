# Background workers

With `REDIS_URL` set, agent jobs and image/PDF reading run on Celery. Without it they run in the web process.

Docker: set `POSTGRES_PASSWORD` and `REDIS_PASSWORD` in `.env`, then `docker compose up --build`.

Manual: start Redis, then `celery -A app.worker.celery worker` with the same `DATABASE_URL`, `REDIS_URL` and AI settings as the web app (not SQLite on separate machines). Logs: `docker compose logs worker`.

Limits:
- Cancelling a running job kills its worker process; an AI provider may still bill the request already sent.
- A job whose worker dies stays `running`; cancel it and submit again.
- Uploads still wait for the worker's result, and agent jobs can delay them when all workers are busy.
- DOCX and XLSX are still read in the web process.

## Background jobs

`POST /api/documents/jobs` returns a job ID; poll `GET /api/jobs/{id}`. Admins: `GET /admin/jobs`. Retry submits a new job. Project-panel uploads still wait for the result.
