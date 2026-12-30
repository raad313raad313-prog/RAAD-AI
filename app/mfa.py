"""MFA setup, session inventory and browser cookie mode."""
import json
import os
import time

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import main as m, providers, security_core as core
from app.auth import JWT_SECRET_KEY, decode_access_token, verify_password

router = APIRouter()
ACCESS, REFRESH, CSRF = "raad_access", "raad_refresh", "raad_csrf"


def check_code(db, user_id, code):
    """Accept a current TOTP code or an unused recovery code, once."""
    row = db.get(m.MFA, user_id)
    code = code.strip()
    if len(code) == 6 and code.isdigit():
        secret = providers.cipher().decrypt(row.secret_encrypted.encode()).decode()
        step = core.match_step(secret, code, time.time(), row.last_step)
        ok = step is not None and db.query(m.MFA).filter(m.MFA.user_id == user_id, m.MFA.last_step < step
                                                          ).update({"last_step": step}) == 1
    else:
        ok = db.query(m.RecoveryCode).filter_by(user_id=user_id, code_hash=core.code_hash(code)).delete() == 1
    db.commit()
    return ok


class Password(BaseModel):
    password: str = Field(min_length=8, max_length=128)


class Code(BaseModel):
    code: str = Field(min_length=6, max_length=32)


class Disable(Password, Code):
    pass


@router.get("/auth/mfa")
def status(user=Depends(m.get_current_user), db: Session = Depends(m.get_db)):
    row = db.get(m.MFA, user.id)
    return {"enabled": bool(row and row.enabled),
            "recovery_codes_left": db.query(m.RecoveryCode).filter_by(user_id=user.id).count()}


@router.post("/auth/mfa/setup")
def setup(req: Password, user=Depends(m.get_current_user), db: Session = Depends(m.get_db)):
    if not verify_password(req.password, user.password_hash):
        raise HTTPException(400, "Password is incorrect")
    row = db.get(m.MFA, user.id) or m.MFA(user_id=user.id)
    if row.enabled:
        raise HTTPException(409, "MFA is already enabled")
    secret = core.new_secret()
    row.secret_encrypted = providers.cipher().encrypt(secret.encode()).decode()
    row.enabled, row.last_step = False, 0
    db.add(row)
    db.commit()
    return {"secret": secret, "uri": f"otpauth://totp/RAAD%20AI:{user.id}?secret={secret}&issuer=RAAD%20AI"}


@router.post("/auth/mfa/enable")
def enable(req: Code, user=Depends(m.get_current_user), db: Session = Depends(m.get_db)):
    row = db.get(m.MFA, user.id)
    if not row or row.enabled or not req.code.isdigit() or not check_code(db, user.id, req.code):
        raise HTTPException(400, "Invalid code")
    codes = core.recovery_codes()
    db.get(m.MFA, user.id).enabled = True
    db.query(m.RecoveryCode).filter_by(user_id=user.id).delete()
    db.add_all(m.RecoveryCode(user_id=user.id, code_hash=core.code_hash(c)) for c in codes)
    m.audit(db, "mfa_enabled", user.id)
    return {"recovery_codes": codes}


@router.post("/auth/mfa/disable")
def disable(req: Disable, user=Depends(m.get_current_user), db: Session = Depends(m.get_db)):
    row = db.get(m.MFA, user.id)
    if not row or not row.enabled or not verify_password(req.password, user.password_hash) \
            or not check_code(db, user.id, req.code):
        raise HTTPException(400, "Password or code is incorrect")
    db.query(m.RecoveryCode).filter_by(user_id=user.id).delete()
    db.query(m.MFA).filter_by(user_id=user.id).delete()
    m.audit(db, "mfa_disabled", user.id)
    return {"success": True}


@router.get("/auth/sessions")
def sessions(user=Depends(m.get_current_user), db: Session = Depends(m.get_db)):
    rows = db.query(m.LoginSession).filter(
        m.LoginSession.user_id == user.id, m.LoginSession.revoked == 0,
        m.LoginSession.version == m.token_version(db, user.id),
        m.LoginSession.last_used >= int(time.time()) - 30 * 86400).order_by(m.LoginSession.last_used.desc())
    return {"sessions": [{"id": r.id, "device": r.agent, "ip": r.ip, "created_at": r.created_at,
                          "last_used": r.last_used} for r in rows]}


@router.delete("/auth/sessions/{sid}")
def revoke_session(sid: str, user=Depends(m.get_current_user), db: Session = Depends(m.get_db)):
    if not db.query(m.LoginSession).filter_by(id=sid, user_id=user.id).update({"revoked": 1}):
        raise HTTPException(404, "Session not found")
    m.audit(db, "session_revoked", user.id)
    return {"success": True}


@router.get("/auth.js")
def auth_script():
    return Response((m.WEB_DIR / "auth.js").read_text(encoding="utf-8"), media_type="application/javascript")


@router.get("/security")
def security_page():
    return Response((m.WEB_DIR / "security.html").read_text(encoding="utf-8"), media_type="text/html")


async def cookie_auth(request, call_next):
    """CSRF check for cookie requests; move issued tokens into HttpOnly cookies for browser clients."""
    path, access = request.url.path, request.cookies.get(ACCESS)
    header = request.headers.get("authorization", "")
    bearer = header.startswith("Bearer ") and header[7:] != core.PLACEHOLDER
    exempt = path in ("/auth/login", "/auth/register", "/auth/refresh", "/auth/logout")
    if access and not bearer and not exempt and request.method not in ("GET", "HEAD", "OPTIONS") \
            and request.headers.get("x-csrf-token", "") != core.csrf_token(JWT_SECRET_KEY, access):
        return JSONResponse({"detail": "CSRF check failed"}, 403)
    response = await call_next(request)
    issues = path in ("/auth/login", "/auth/register", "/auth/refresh", "/auth/password")
    if request.headers.get("x-auth-mode") != "cookie" or response.status_code != 200 \
            or not (issues or path in ("/auth/logout", "/auth/logout-all", "/api/account/delete")):
        return response
    body = json.loads(b"".join([chunk async for chunk in response.body_iterator]))
    secure = os.getenv("COOKIE_SECURE", "true").lower() != "false"
    token, refresh = body.get("access_token"), body.get("refresh_token")
    if issues:
        body.update({k: core.PLACEHOLDER for k in ("access_token", "refresh_token") if k in body})
    kept = {k: v for k, v in response.headers.items() if k not in ("content-length", "content-type")}
    out = JSONResponse(body, headers={**kept, "Cache-Control": "no-store"})
    if issues and token:
        common = {"secure": secure, "samesite": "strict", "max_age": 30 * 86400}
        out.set_cookie(ACCESS, token, httponly=True, path="/", **{**common, "max_age": 3600})
        out.set_cookie(CSRF, core.csrf_token(JWT_SECRET_KEY, token), path="/", **common)
        if refresh:
            out.set_cookie(REFRESH, refresh, httponly=True, path="/auth", **common)
    else:
        out.delete_cookie(ACCESS, path="/")
        out.delete_cookie(CSRF, path="/")
        out.delete_cookie(REFRESH, path="/auth")
    return out
