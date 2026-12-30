"""Password reset by email, account export and deletion, admin user management."""
import logging
import os
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

import jwt
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import main as m
from app import rbac
from app.auth import hash_password, verify_password
from app.extra import Document, revoke

logger = logging.getLogger("raad_ai.account")
router = APIRouter()


def reset_key():
    # A separate key, so a reset token can never work as a login token.
    secret = os.getenv("JWT_SECRET_KEY", "")
    if not secret:
        raise HTTPException(503, "Server is not configured")
    return secret + ":password-reset"


def send_mail(to, body):
    try:
        msg = EmailMessage()
        msg["Subject"], msg["From"], msg["To"] = ("RAAD AI email verification" if "#verify=" in body else "RAAD AI password reset"), os.environ["SMTP_FROM"], to
        msg.set_content(body)
        with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.getenv("SMTP_PORT", "587")), timeout=20) as server:
            server.starttls()
            server.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
            server.send_message(msg)
    except Exception:
        logger.error("Could not send account email; check SMTP settings")


class Forgot(BaseModel):
    email: str = Field(min_length=5, max_length=254)


class Reset(BaseModel):
    token: str = Field(max_length=1000)
    new_password: str = Field(min_length=8, max_length=128)


@router.post("/auth/forgot")
def forgot(req: Forgot, tasks: BackgroundTasks, db: Session = Depends(m.get_db)):
    url = os.getenv("PUBLIC_URL", "").rstrip("/")
    if not (os.getenv("SMTP_HOST") and url):
        raise HTTPException(503, "Password reset email is not configured")
    user = db.query(m.User).filter(m.User.email == req.email.strip().lower()).first()
    if user:
        token = jwt.encode({"sub": str(user.id), "ver": m.token_version(db, user.id),
                            "exp": datetime.now(timezone.utc) + timedelta(minutes=30)}, reset_key(), "HS256")
        tasks.add_task(send_mail, user.email, f"Reset your password (30 minutes): {url}/#reset={token}")
    return {"success": True}


@router.post("/auth/reset")
def reset(req: Reset, db: Session = Depends(m.get_db)):
    try:
        data = jwt.decode(req.token, reset_key(), algorithms=["HS256"])
        user = db.get(m.User, int(data["sub"]))
        assert user and data["ver"] == m.token_version(db, user.id)
    except (jwt.PyJWTError, AssertionError, KeyError, ValueError):
        raise HTTPException(400, "Invalid or expired reset link")
    user.password_hash = hash_password(req.new_password)
    who = m.throttle_keys(user.email, "")[1][0]
    db.query(m.LoginThrottle).filter(m.LoginThrottle.key.startswith(who)).delete(synchronize_session=False)
    revoke(db, user.id)  # also makes the link single-use
    m.audit(db, "password_reset", user.id)
    return {"success": True}


@router.get("/api/account/export")
def export_account(user=Depends(m.get_current_user), db: Session = Depends(m.get_db)):
    chats = db.query(m.ChatSession).filter(m.ChatSession.user_id == user.id).all()
    mine = lambda model: db.query(model).filter(model.user_id == user.id).all()
    return {"user": {"name": user.name, "email": user.email},
            "chats": [{"title": c.title, "messages": [{"role": x.role, "content": x.content} for x in
                       db.query(m.ChatMessage).filter(m.ChatMessage.chat_id == c.id).order_by(m.ChatMessage.id)]}
                      for c in chats],
            "memories": [x.content for x in mine(m.UserMemory)],
            "projects": [{"name": p.name, "instructions": p.description, "notes": [n.content for n in
                          db.query(m.ProjectMemory).filter(m.ProjectMemory.project_id == p.id)]}
                         for p in mine(m.Project)],
            "documents": [{"name": d.name, "text": d.text} for d in mine(Document)]}


class Confirm(BaseModel):
    password: str = Field(min_length=8, max_length=128)


@router.post("/api/account/delete")
def delete_account(req: Confirm, user=Depends(m.get_current_user), db: Session = Depends(m.get_db)):
    if not verify_password(req.password, user.password_hash):
        raise HTTPException(400, "Password is incorrect")
    purge(db, user)
    return {"success": True}


def purge(db, user):
    """Delete an account and everything it owns. Shared by self-service and admin deletion."""
    uid = user.id
    rbac.keep_a_super_admin(db, uid)

    def wipe(model, condition):
        db.query(model).filter(condition).delete(synchronize_session=False)

    from app.jobs import Job
    chat_ids = db.query(m.ChatSession.id).filter(m.ChatSession.user_id == uid)
    project_ids = db.query(m.Project.id).filter(m.Project.user_id == uid)
    from app.browser import Shot
    wipe(Shot, Shot.job_id.in_(db.query(Job.id).filter(Job.user_id == uid)))
    from app.voice import VoiceUsage
    wipe(VoiceUsage, VoiceUsage.user_id == uid)
    from app.agents import AgentAccess, AgentMessage, AgentRun
    from app import knowledge as kbm
    for kb in db.query(kbm.KB).filter_by(owner_id=uid).all():
        kbm.drop_kb(db, kb)
    db.flush()  # autoflush is off: remove knowledge bases before the bulk delete of their owner
    wipe(kbm.KBMember, kbm.KBMember.user_id == uid)
    for table in (AgentAccess, AgentMessage, AgentRun):
        wipe(table, table.user_id == uid)
    wipe(m.ChatMessage, m.ChatMessage.chat_id.in_(chat_ids))
    for model in (m.ProjectChat, m.ProjectDocument, m.ProjectMemory):
        wipe(model, model.project_id.in_(project_ids))
    for model in (m.ChatSession, m.Project, Document, m.GeneratedImage, m.UserMemory, m.Usage,
                  m.TokenUsage, m.PendingVerification, Job, m.RefreshToken, m.UserSecurity, m.DisabledUser,
                  rbac.UserRole):
        wipe(model, model.user_id == uid)
    db.query(m.AuditLog).filter(m.AuditLog.user_id == uid).update({"user_id": None}, synchronize_session=False)
    wipe(m.LoginThrottle, m.LoginThrottle.key.startswith(m.throttle_keys(user.email, "")[1][0]))
    wipe(m.RefreshSession, m.RefreshSession.session_id.in_(db.query(m.LoginSession.id).filter_by(user_id=uid)))
    for model in (m.LoginSession, m.RecoveryCode, m.MFA):
        wipe(model, model.user_id == uid)
    wipe(m.User, m.User.id == uid)
    from app import vector
    vector.quietly(vector.forget, uid)
    db.commit()


@router.delete("/admin/users/{user_id}")
def admin_delete(user_id: int, me=Depends(rbac.require("users.delete")), db: Session = Depends(m.get_db)):
    rbac.check_target(db, me.id, user_id)
    purge(db, db.get(m.User, user_id))
    m.audit(db, f"admin_deleted_user:{user_id}", me.id)
    return {"success": True}


class Status(BaseModel):
    disabled: bool


@router.get("/admin/users")
def users(
    q: str = "",
    status: str = "all",
    role: str = "",
    page: int = 1,
    page_size: int = 25,
    _=Depends(rbac.require("users.read")),
    db: Session = Depends(m.get_db),
):
    """Search and page through accounts without exposing credentials or token material."""
    from sqlalchemy import func, or_

    if status not in {"all", "active", "disabled"}:
        raise HTTPException(400, "Invalid status filter")
    if page < 1 or page_size < 1 or page_size > 100:
        raise HTTPException(400, "Invalid pagination")
    query = db.query(m.User)
    term = q.strip()[:254]
    if term:
        query = query.filter(or_(m.User.email.icontains(term, autoescape=True),
                                 m.User.name.icontains(term, autoescape=True)))
    disabled_ids = db.query(m.DisabledUser.user_id)
    if status == "active":
        query = query.filter(~m.User.id.in_(disabled_ids))
    elif status == "disabled":
        query = query.filter(m.User.id.in_(disabled_ids))
    if role:
        role_row = db.query(rbac.Role).filter_by(name=role).first()
        if not role_row:
            raise HTTPException(400, "Unknown role filter")
        if role == "user":
            assigned = db.query(rbac.UserRole.user_id)
            query = query.filter(~m.User.id.in_(assigned))
            env_admin_ids = rbac.env_admins()
            if env_admin_ids:
                query = query.filter(~m.User.id.in_(env_admin_ids))
        elif role == "super_admin":
            env_admin_ids = rbac.env_admins()
            assigned = db.query(rbac.UserRole.user_id).filter(rbac.UserRole.role_id == role_row.id)
            if env_admin_ids:
                query = query.filter(or_(m.User.id.in_(assigned), m.User.id.in_(env_admin_ids)))
            else:
                query = query.filter(m.User.id.in_(assigned))
        else:
            query = query.join(rbac.UserRole, rbac.UserRole.user_id == m.User.id).filter(
                rbac.UserRole.role_id == role_row.id
            )
    total = query.count()
    rows = query.order_by(m.User.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    disabled = {r.user_id for r in db.query(m.DisabledUser).filter(
        m.DisabledUser.user_id.in_([u.id for u in rows])
    )}
    return {
        "users": [{
            "id": u.id, "name": u.name, "email": u.email,
            "created_at": u.created_at.isoformat() if u.created_at else None,
            "disabled": u.id in disabled, "role": rbac.role_of(db, u.id),
        } for u in rows],
        "total": total, "page": page, "page_size": page_size,
        "pages": (total + page_size - 1) // page_size,
    }


@router.get("/admin/users/{user_id}/sessions")
def user_sessions(user_id: int, _=Depends(rbac.require("users.read")), db: Session = Depends(m.get_db)):
    if not db.get(m.User, user_id):
        raise HTTPException(404, "User not found")
    import time
    rows = (db.query(m.RefreshToken).filter(
        m.RefreshToken.user_id == user_id,
        m.RefreshToken.used == 0,
        m.RefreshToken.expires_at >= int(time.time()),
        m.RefreshToken.version == m.token_version(db, user_id),
    ).order_by(m.RefreshToken.expires_at.desc()).all())
    return {"sessions": [{"expires_at": r.expires_at, "created_at": None} for r in rows],
            "count": len(rows), "note": "Session identifiers are not stored; revocation is per account."}


@router.post("/admin/users/{user_id}/revoke-sessions")
def revoke_user_sessions(
    user_id: int,
    me=Depends(rbac.require("users.manage")),
    db: Session = Depends(m.get_db),
):
    rbac.check_target(db, me.id, user_id)
    revoke(db, user_id)
    m.audit(db, f"admin_sessions_revoked:{user_id}", me.id)
    return {"success": True}


@router.patch("/admin/users/{user_id}")
def set_status(user_id: int, req: Status, me=Depends(rbac.require("users.manage")), db: Session = Depends(m.get_db)):
    rbac.check_target(db, me.id, user_id)
    if req.disabled:
        rbac.keep_a_super_admin(db, user_id)
    row = db.get(m.DisabledUser, user_id)
    if req.disabled and not row:
        db.add(m.DisabledUser(user_id=user_id))
        revoke(db, user_id)
    elif row and not req.disabled:
        db.delete(row)
    m.audit(db, f"{'user_disabled' if req.disabled else 'user_enabled'}:{user_id}", me.id)
    return {"success": True}
