"""Celery worker: celery -A app.worker.celery worker"""
import asyncio
import base64
import contextvars
import io
import os

from celery import Celery
from celery.signals import worker_process_init

local = contextvars.ContextVar("in_worker", default=False)
url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
limit = int(os.getenv("CELERY_TASK_TIME_LIMIT", "900"))
celery = Celery("raad", broker=os.getenv("CELERY_BROKER_URL", url), backend=os.getenv("CELERY_RESULT_BACKEND", url))
celery.conf.update(task_time_limit=limit, result_expires=300, worker_prefetch_multiplier=1,
                   task_soft_time_limit=int(os.getenv("CELERY_TASK_SOFT_TIME_LIMIT", str(limit - 30))),
                   broker_transport_options={"visibility_timeout": limit + 60})


def enabled():
    return bool(os.getenv("REDIS_URL") or os.getenv("CELERY_BROKER_URL"))


@worker_process_init.connect
def fresh_connections(**_):
    from app.main import engine
    engine.dispose(close=False)


def offload():
    return enabled() and not local.get()


@celery.task(name="raad.extract")
def extract_task(name, data):
    from fastapi import HTTPException, UploadFile
    from app.advanced import extract_file
    local.set(True)
    upload = UploadFile(file=io.BytesIO(base64.b64decode(data)), filename=name)
    try:
        return asyncio.run(extract_file(upload, None))
    except HTTPException as exc:
        return {"error": exc.status_code, "detail": exc.detail}


@celery.task(name="raad.document")
def document_task(job_id, data):
    from app import jobs
    local.set(True)
    if jobs.claim(job_id):
        asyncio.run(jobs.process_document(job_id, base64.b64decode(data)))


@celery.task(name="raad.index", autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
def index_task(kind, ref, user_id):
    from app.vector import sync
    sync(kind, ref, user_id)


@celery.task(name="raad.browser")
def browser_task(job_id, model, save):
    from app import browser, jobs, main as m, usage_tracking
    if not jobs.claim(job_id):
        return
    with m.SessionLocal() as db:
        job = db.get(jobs.Job, job_id)
        usage_tracking.current_user.set(job.user_id)
        task = job.task
    asyncio.run(browser.browse(job_id, task, model, save))  # no automatic retry: actions have side effects


@celery.task(name="raad.agent")
def agent_task(job_id, model):
    from app import main as m, jobs, usage_tracking
    with m.SessionLocal() as db:
        # Claim atomically: cancelled or duplicate deliveries do nothing.
        claimed = db.query(jobs.Job).filter(jobs.Job.id == job_id, jobs.Job.status == "queued").update({"status": "running", "started_at": jobs.now()})
        db.commit()
        if not claimed:
            return
        job = db.get(jobs.Job, job_id)
        task, user_id = job.task, job.user_id
    usage_tracking.current_user.set(user_id)
    try:
        asyncio.run(jobs.execute(job_id, task, model))
    except Exception:
        jobs.update(job_id, "failed", status="failed")
        raise


def read_in_worker(name, data):
    """Extract on a worker and wait (used by the synchronous upload APIs)."""
    from fastapi import HTTPException
    result = None
    try:
        result = extract_task.apply_async((name, base64.b64encode(data).decode()), expires=120)
        out = result.get(timeout=180)
    except Exception:
        raise HTTPException(503, "Document worker failed or is unavailable")
    finally:
        if result:
            try:
                result.forget()
            except Exception:
                pass
    if "error" in out:
        raise HTTPException(out["error"], out["detail"])
    return out
