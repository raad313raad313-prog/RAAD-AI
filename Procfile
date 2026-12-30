web: alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT --no-access-log --timeout-graceful-shutdown 30
worker: celery -A app.worker.celery worker
