"""Background agent jobs (plan, execute, synthesize, cancel), email verification and admin stats.
Jobs run inside the web process: a restart interrupts them."""
import asyncio
import base64
import io
import logging
import os
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import Column, DateTime, Integer, String, Text, ForeignKey, func
from sqlalchemy.orm import Session

from app import account, main as m, rbac, worker
from app.advanced import AGENTS
from app.ai import ask_ai
from app.orchestrator import parse_plan, run_plan
from app.tools import registry

logger = logging.getLogger("raad_ai.jobs")
router = APIRouter()
running: dict[int, asyncio.Task] = {}


class Job(m.Base):
    __tablename__ = "agent_jobs"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    task = Column(Text, nullable=False)
    status = Column(String(20), nullable=False, default="running")
    log = Column(Text, nullable=False, default="")
    result = Column(Text, nullable=False, default="")


    kind = Column(String(20), nullable=False, default="agent", server_default="agent")
    progress = Column(Integer, nullable=False, default=0, server_default="0")
    created_at = Column(DateTime(timezone=True), default=lambda: now())
    started_at = Column(DateTime(timezone=True))
    finished_at = Column(DateTime(timezone=True))


def now():
    return datetime.now(timezone.utc)


def claim(job_id):
    """queued -> running, once; cancelled or duplicate deliveries get False."""
    with m.SessionLocal() as db:
        n = db.query(Job).filter(Job.id == job_id, Job.status == "queued").update({"status": "running", "started_at": now()})
        db.commit()
        return bool(n)


async def process_document(job_id, raw):
    from fastapi import UploadFile
    from app import ocr
    from app.advanced import extract_file
    from app.extra import Document
    with m.SessionLocal() as db:
        job = db.get(Job, job_id)
        name, user_id = job.task, job.user_id
    ocr.progress.set(lambda value: update(job_id, progress=value))
    update(job_id, "reading", progress=5)
    try:
        data = await extract_file(UploadFile(file=io.BytesIO(raw), filename=name), None)
        with m.SessionLocal() as db:
            if db.get(Job, job_id).status == "cancelled":
                return
            if not data.get("text", "").strip():
                return update(job_id, "No readable text in this file", status="failed")
            if db.query(Document).filter(Document.user_id == user_id).count() >= 50:
                return update(job_id, "Document limit (50) reached", status="failed")
            db.add(Document(user_id=user_id, name=name[:255], text=data["text"]))
            db.commit()
        update(job_id, "done", status="completed", progress=100, result=f"Saved: {name}")
    except asyncio.CancelledError:
        update(job_id, "cancelled", status="cancelled")
    except Exception:
        logger.exception("Document job %s failed", job_id)
        update(job_id, "Could not read this file", status="failed")
    finally:
        running.pop(job_id, None)


class JobRequest(BaseModel):
    task: str = Field(min_length=2, max_length=12000)
    model: str = Field(default="openai/gpt-4o-mini", max_length=150)


def update(job_id, line="", **values):
    with m.SessionLocal() as db:
        job = db.get(Job, job_id)
        if job and job.status != "cancelled":
            if values.get("status") in ("completed", "partial", "failed", "cancelled"):
                job.finished_at = now()
            job.log += line + "\n" if line else ""
            for key, value in values.items():
                setattr(job, key, value)
            db.commit()


async def execute(job_id, task, model):
    async def ask(system, content):
        retries = int(os.getenv("CELERY_MAX_RETRIES", "1"))
        for attempt in range(retries + 1):
            try:
                return await asyncio.wait_for(ask_ai([{"role": "system", "content": system},
                                                      {"role": "user", "content": content}], model), 120)
            except Exception:
                if attempt >= retries:
                    raise
                await asyncio.sleep(2 ** attempt)

    one_approval = asyncio.Lock()

    async def approve(action):
        from app import browser
        async with one_approval:
            if await browser.approval(job_id, action):
                return True
            if browser.state(job_id) != "running":  # rejected or cancelled: stop the whole job
                raise asyncio.CancelledError
            return False

    async def tool(name, args):
        with m.SessionLocal() as db:  # checked at every call, not only when the job started
            uid = db.get(Job, job_id).user_id
            if db.get(m.DisabledUser, uid) or db.get(m.PendingVerification, uid):
                return {"status": "rejected", "output": "Account is not allowed to use tools"}
        result = await registry.call(name, args, uid, approve)
        with m.SessionLocal() as db:
            m.audit(db, f"tool:{name[:30]}:{result['status']}"[:50], uid)
        return result

    def log(line, percent):
        update(job_id, line, **({} if percent is None else {"progress": percent}))

    ids = {a["id"] for a in AGENTS}

    async def work():
        log("planning", None)
        tools = "; ".join(f"{t['name']}({', '.join(t['args'])}): {t['description']}" for t in registry.describe())
        reply = await ask(
            'Break the task into 1-6 steps. Reply only with a JSON list. A step is {"agent":id,"task":text,"after":[numbers '
            'of earlier steps it needs, from 1]} or {"tool":name,"args":{},"after":[]}. Use a tool only if the task needs it. '
            "Agent ids: " + ", ".join(a["id"] for a in AGENTS) + ". Tools: " + tools, task)
        return await run_plan(task, parse_plan(reply, task, ids), ask, tool, log, ids)

    try:
        outcome = await asyncio.wait_for(work(), int(os.getenv("AGENT_JOB_TIMEOUT", "840")))
        extra = {"progress": 100} if outcome["status"] != "failed" else {}
        update(job_id, "done", **outcome, **extra)
    except asyncio.CancelledError:
        update(job_id, "cancelled", status="cancelled")
    except asyncio.TimeoutError:
        update(job_id, "time limit reached", status="failed")
    except Exception:
        logger.exception("Job %s failed", job_id)
        update(job_id, "failed", status="failed")
    finally:
        running.pop(job_id, None)


def own_job(db, job_id, user_id):
    job = db.query(Job).filter(Job.id == job_id, Job.user_id == user_id).first()
    if not job:
        raise HTTPException(404, "Job not found")
    return job


@router.get("/api/tools")
def list_tools(user=Depends(m.get_current_user)):
    return {"tools": registry.describe()}


@router.post("/api/jobs")
async def start_job(req: JobRequest, user=Depends(m.metered), db: Session = Depends(m.get_db)):
    active = db.query(Job).filter(Job.user_id == user.id, Job.status.in_(["queued", "running", "approval"])).all()
    if sum(worker.enabled() or j.id in running for j in active) >= 2:
        raise HTTPException(429, "Two jobs are already running")
    job = Job(user_id=user.id, task=req.task)
    db.add(job)
    if worker.enabled():
        job.status = "queued"
    db.commit()
    if not worker.enabled():
        job.started_at = now()
        db.commit()
        running[job.id] = asyncio.create_task(execute(job.id, req.task, req.model))
        return {"id": job.id}
    try:
        worker.agent_task.apply_async((job.id, req.model), task_id=f"agent-{job.id}")
    except Exception:
        update(job.id, "queue unavailable", status="failed")
        raise HTTPException(503, "Background queue is unavailable")
    return {"id": job.id}


@router.get("/api/jobs/{job_id}")
def job_status(job_id: int, user=Depends(m.get_current_user), db: Session = Depends(m.get_db)):
    job = own_job(db, job_id, user.id)
    lost = not worker.enabled() and job.status in ("running", "approval") and job.id not in running
    status = "interrupted" if lost else job.status
    return {"id": job.id, "kind": job.kind, "progress": job.progress, "created_at": job.created_at,
            "started_at": job.started_at, "finished_at": job.finished_at, "status": status, "log": job.log, "result": job.result}


@router.post("/api/jobs/{job_id}/cancel")
async def cancel_job(job_id: int, user=Depends(m.get_current_user), db: Session = Depends(m.get_db)):
    own_job(db, job_id, user.id)
    if job_id in running:
        running[job_id].cancel()
    elif worker.enabled():
        db.query(Job).filter(Job.id == job_id, Job.status.in_(["queued", "running", "approval"])).update(
            {"status": "cancelled", "finished_at": now()}, synchronize_session=False)
        db.commit()
        try:
            worker.celery.control.revoke(f"agent-{job_id}", terminate=True)
        except Exception:
            logger.warning("Could not reach workers to revoke job %s", job_id)
    return {"success": True}


class Token(BaseModel):
    token: str = Field(max_length=1000)


def verify_key():
    return account.reset_key() + ":verify"


def send_verification(user):
    token = jwt.encode({"sub": str(user.id), "exp": datetime.now(timezone.utc) + timedelta(hours=24)},
                       verify_key(), "HS256")
    account.send_mail(user.email, f"Verify your email (24 hours): {os.getenv('PUBLIC_URL', '').rstrip('/')}/#verify={token}")


@router.post("/auth/resend-verification")
def resend(user=Depends(m.get_current_user), db: Session = Depends(m.get_db)):
    if db.get(m.PendingVerification, user.id):
        send_verification(user)
    return {"success": True}


@router.post("/auth/verify")
def verify(req: Token, db: Session = Depends(m.get_db)):
    try:
        uid = int(jwt.decode(req.token, verify_key(), algorithms=["HS256"])["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(400, "Invalid or expired verification link")
    if not db.query(m.PendingVerification).filter(m.PendingVerification.user_id == uid).delete():
        raise HTTPException(400, "Invalid or expired verification link")  # single use
    db.commit()
    return {"success": True}


@router.get("/admin/stats")
def stats(_=Depends(rbac.require("analytics.read")), db: Session = Depends(m.get_db)):
    db.execute(m.text("SELECT 1"))
    usage = (db.query(m.TokenUsage.model, func.sum(m.TokenUsage.prompt_tokens),
                      func.sum(m.TokenUsage.completion_tokens), func.sum(m.TokenUsage.cost))
             .group_by(m.TokenUsage.model).all())
    jobs = db.query(Job.status, func.count()).group_by(Job.status).all()
    return {"database": "ok", "users": db.query(m.User).count(), "jobs": {s: n for s, n in jobs},
            "usage": [{"model": a, "input": b, "output": c, "reported_cost": d} for a, b, c, d in usage],
            "provider": os.getenv("AI_BASE_URL") or "OpenRouter"}


@router.post("/api/documents/jobs")
async def start_document(file: UploadFile = File(...), user=Depends(m.get_current_user), db: Session = Depends(m.get_db)):
    raw = await file.read(15 * 1024 * 1024 + 1)
    if len(raw) > 15 * 1024 * 1024:
        raise HTTPException(413, "File exceeds 15 MB limit")
    active = db.query(Job).filter(Job.user_id == user.id, Job.kind == "document",
                                  Job.status.in_(["queued", "running"])).all()
    if sum(worker.enabled() or j.id in running for j in active) >= 2:
        raise HTTPException(429, "Two documents are already processing")
    job = Job(user_id=user.id, kind="document", task=(file.filename or "upload")[:255], status="queued")
    db.add(job)
    db.commit()
    if not worker.enabled():
        claim(job.id)
        running[job.id] = asyncio.create_task(process_document(job.id, raw))
    else:
        try:
            worker.document_task.apply_async((job.id, base64.b64encode(raw).decode()), task_id=f"agent-{job.id}")
        except Exception:
            update(job.id, "queue unavailable", status="failed")
            raise HTTPException(503, "Background queue is unavailable")
    return {"id": job.id}


@router.get("/admin/jobs")
def admin_jobs(status: str = "", offset: int = 0, _=Depends(rbac.require("jobs.read")), db: Session = Depends(m.get_db)):
    q = db.query(Job)
    if status:
        q = q.filter(Job.status == status)
    keys = ("id", "user_id", "kind", "status", "progress", "created_at", "started_at", "finished_at")
    return {"total": q.count(), "jobs": [{k: getattr(j, k) for k in keys}
                                         for j in q.order_by(Job.id.desc()).offset(max(offset, 0)).limit(50)]}
