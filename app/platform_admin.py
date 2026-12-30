"""Admin overview, security events and per-user activity, all from real data."""
import shutil
import time
from collections import Counter
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import distinct, func, or_, text
from sqlalchemy.orm import Session

from app import main as m, monitoring, rbac
from app.agents import AgentRun
from app.jobs import Job

router = APIRouter()
STARTED = time.time()
SECURITY = ("login_failed", "login_locked", "login_after_failures", "refresh_reuse", "access_denied",
            "password_reset", "password_changed", "logout_all", "role_set", "user_disabled",
            "user_enabled", "admin_sessions_revoked", "admin_deleted_user",
            "login_new_device", "session_revoked", "mfa_enabled", "mfa_disabled")


async def count_requests(request, call_next):
    try:
        response = await call_next(request)
    except Exception:
        monitoring.note(500)
        raise
    monitoring.note(response.status_code)
    return response


def now():
    return datetime.now(timezone.utc)


@router.get("/admin/overview")
def overview(_=Depends(rbac.require("analytics.read")), db: Session = Depends(m.get_db)):
    start = time.monotonic()
    db.execute(text("SELECT 1"))
    latency = round((time.monotonic() - start) * 1000, 1)
    week, day = now() - timedelta(days=7), now() - timedelta(days=1)
    since = week.date().isoformat()
    disk = shutil.disk_usage(".")
    grouped = lambda model, after: dict(db.query(model.status, func.count())
                                        .filter(model.created_at >= after).group_by(model.status).all())
    return {
        "total_users": db.query(m.User).count(),
        "new_users_7d": db.query(m.User).filter(m.User.created_at >= week).count(),
        "active_users_7d": db.query(func.count(distinct(m.Usage.user_id))).filter(m.Usage.day >= since).scalar(),
        "ai_requests_7d": db.query(func.sum(m.Usage.requests)).filter(m.Usage.day >= since).scalar() or 0,
        "model_tokens_7d": dict(db.query(m.TokenUsage.model,
                                         func.sum(m.TokenUsage.prompt_tokens + m.TokenUsage.completion_tokens))
                                .filter(m.TokenUsage.day >= since).group_by(m.TokenUsage.model).all()),
        "jobs_24h": grouped(Job, day),
        "managed_agent_runs_24h": grouped(AgentRun, day),
        "database_latency_ms": latency,
        "disk_used_percent": round(100 * disk.used / disk.total),
        "uptime_minutes": int((time.time() - STARTED) / 60),
        "http_this_process_since_start": dict(monitoring.counts),
    }


def kinds(db, after):
    totals = Counter()
    rows = db.query(m.AuditLog.event, func.count()).filter(m.AuditLog.created_at >= after)
    for event, n in rows.group_by(m.AuditLog.event):
        totals[event.split(":")[0]] += n
    return totals


def rows_out(query):
    return [{"user_id": r.user_id, "event": r.event, "at": r.created_at} for r in query]


@router.get("/admin/security")
def security(_=Depends(rbac.require("security.read")), db: Session = Depends(m.get_db)):
    day = now() - timedelta(days=1)
    last_day = kinds(db, day)
    match = or_(*(or_(m.AuditLog.event == k, m.AuditLog.event.startswith(k + ":", autoescape=True)) for k in SECURITY))
    events = db.query(m.AuditLog).filter(m.AuditLog.created_at >= day, match).order_by(m.AuditLog.id.desc()).limit(50)
    return {"alerts": monitoring.alerts(kinds(db, now() - timedelta(hours=1)), last_day),
            "counts_24h": {k: last_day[k] for k in SECURITY if last_day[k]}, "events": rows_out(events)}


@router.get("/admin/users/{user_id}/activity")
def activity(user_id: int, _=Depends(rbac.require("audit.read")), db: Session = Depends(m.get_db)):
    if not db.get(m.User, user_id):
        raise HTTPException(404, "User not found")
    since = (now() - timedelta(days=30)).date().isoformat()
    used = db.query(func.sum(m.Usage.requests)).filter(m.Usage.user_id == user_id, m.Usage.day >= since).scalar()
    events = db.query(m.AuditLog).filter(m.AuditLog.user_id == user_id).order_by(m.AuditLog.id.desc()).limit(50)
    return {"requests_30d": used or 0, "events": rows_out(events)}
