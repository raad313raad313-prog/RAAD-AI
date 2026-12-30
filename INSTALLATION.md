# Installation

## Local
- Install Python 3.11 or newer and PostgreSQL.
- Create a virtual environment: `python -m venv .venv` then activate it.
- Install packages: `pip install -r requirements.txt`.
- Copy `.env.example` as `.env`.
- Configure `DATABASE_URL` (SQLAlchemy PostgreSQL URL), a unique high-entropy `JWT_SECRET_KEY`, and provider key(s).
- Set `CORS_ORIGINS` to the local frontend origin(s).
- Run `uvicorn app.main:app --reload`.

The application currently initializes legacy tables with SQLAlchemy `create_all` and an in-app compatibility alteration. Alembic is included as a dependency but a fully versioned migration history has not yet been authored; do not treat schema changes as migration-complete.

## Background jobs

Run `alembic upgrade head` before starting. For workers, start Redis, set `REDIS_URL`, then `celery -A app.worker.celery worker`.

## Upgrading to the hardened sign-in
Back up the database, set `PROVIDER_ENCRYPTION_KEY`, run `alembic upgrade head` (0009-0011). Local HTTP: `COOKIE_SECURE=false`. See [SECURITY.md](SECURITY.md).
