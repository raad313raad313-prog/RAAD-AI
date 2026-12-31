"""AI providers and models. Any OpenAI-compatible endpoint; API keys are encrypted at rest."""
import ipaddress
import os
import socket
from urllib.parse import urlparse

import httpx
from cryptography.fernet import Fernet
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Boolean, Column, ForeignKey, Integer, String
from sqlalchemy.orm import Session

from app import main as m, rbac

router = APIRouter()


class Provider(m.Base):
    __tablename__ = "ai_providers"
    id = Column(Integer, primary_key=True)
    name = Column(String(50), unique=True, nullable=False)
    base_url = Column(String(300), nullable=False)
    key_encrypted = Column(String(1000), nullable=False)
    enabled = Column(Boolean, nullable=False, default=True)
    last_status = Column(String(60))


class AIModel(m.Base):
    __tablename__ = "ai_models"
    id = Column(Integer, primary_key=True)
    provider_id = Column(Integer, ForeignKey("ai_providers.id"), nullable=False, index=True)
    model_id = Column(String(150), unique=True, nullable=False)
    enabled = Column(Boolean, nullable=False, default=True)
    fallback = Column(String(150))


def cipher():
    try:
        return Fernet(os.environ["PROVIDER_ENCRYPTION_KEY"])
    except (KeyError, ValueError):
        raise HTTPException(503, "PROVIDER_ENCRYPTION_KEY is missing or invalid")


def check_url(url):
    """HTTPS to a public address only, so a provider cannot point into the private network."""
    parts = urlparse(url)
    try:
        ips = {a[4][0] for a in socket.getaddrinfo(parts.hostname, parts.port or 443)}
        ok = parts.scheme == "https" and not parts.username and all(ipaddress.ip_address(i).is_global for i in ips)
    except (OSError, ValueError, TypeError):
        ok = False
    if not ok:
        raise HTTPException(400, "Base URL must be a public https address")


def free_only():
    """Fail closed: paid providers are disabled unless explicitly opted out."""
    return os.getenv("RAAD_FREE_ONLY", "true").strip().lower() not in ("0", "false", "no", "off")


def routes(model):
    """Return only explicitly free routes while free-only mode is enabled."""
    if free_only():
        # Cloud mode is opt-in. Pin requests to OpenRouter's free-only router
        # or a catalog model whose ID explicitly ends in :free. Never attach
        # paid tools or add paid fallbacks in this path.
        if os.getenv("RAAD_FREE_CLOUD", "false").strip().lower() in ("1", "true", "yes", "on"):
            api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
            if not api_key:
                raise RuntimeError("OPENROUTER_API_KEY is required for free cloud AI")
            cloud_model = os.getenv("RAAD_FREE_CLOUD_MODEL", "openrouter/free").strip()
            if cloud_model != "openrouter/free" and not cloud_model.endswith(":free"):
                raise RuntimeError("Free cloud model must be openrouter/free or a model ID ending in :free")
            return [(
                "https://openrouter.ai/api/v1/chat/completions",
                {
                    "Authorization": "Bearer " + api_key,
                    "Content-Type": "application/json",
                    "HTTP-Referer": "https://raad-ai-gkin.onrender.com",
                    "X-Title": "RAAD AI (Free)"
                },
                cloud_model
            )]

        base = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1").strip().rstrip("/")
        local_model = os.getenv("OLLAMA_MODEL", "qwen2.5:7b").strip()
        parts = urlparse(base)
        if parts.scheme != "http" or parts.hostname not in {"127.0.0.1", "localhost", "::1", "host.docker.internal"} or parts.username:
            raise RuntimeError("Free-only Ollama URL must point to localhost or host.docker.internal")
        if not local_model:
            raise RuntimeError("OLLAMA_MODEL is not configured")
        return [(base + "/chat/completions", {"Content-Type": "application/json"}, local_model)]
    if m.SessionLocal is None:
        return [None]
    found, seen = [], set()
    with m.SessionLocal() as db:
        row = db.query(AIModel).filter_by(model_id=model).first()
        if not row:
            return [None]
        while row and row.model_id not in seen and len(seen) < 3:
            seen.add(row.model_id)
            p = db.get(Provider, row.provider_id)
            if row.enabled and p.enabled:
                key = cipher().decrypt(p.key_encrypted.encode()).decode()
                found.append((p.base_url + "/chat/completions", {"Authorization": "Bearer " + key}, row.model_id))
            row = db.query(AIModel).filter_by(model_id=row.fallback).first() if row.fallback else None
    if not found:
        raise RuntimeError("This model is currently unavailable")
    return found


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProviderBody(Strict):
    name: str = Field(min_length=2, max_length=50)
    base_url: str = Field(max_length=300)
    api_key: str = Field(default="", max_length=500)
    enabled: bool = True


class ModelBody(Strict):
    provider_id: int
    model_id: str = Field(min_length=1, max_length=150)
    enabled: bool = True
    fallback: str | None = Field(default=None, max_length=150)


read, manage = rbac.require("providers.read"), rbac.require("providers.manage")


def get_or_404(db, table, row_id):
    row = db.get(table, row_id)
    if not row:
        raise HTTPException(404, "Not found")
    return row


@router.get("/admin/providers")
def listing(_=Depends(read), db: Session = Depends(m.get_db)):
    return {"providers": [{"id": p.id, "name": p.name, "base_url": p.base_url, "enabled": p.enabled,
                           "has_key": True, "last_status": p.last_status} for p in db.query(Provider)],
            "models": [{"id": x.id, "provider_id": x.provider_id, "model_id": x.model_id,
                        "enabled": x.enabled, "fallback": x.fallback} for x in db.query(AIModel)]}


def save_provider(db, me, row, req):
    url = req.base_url.strip().rstrip("/")
    check_url(url)
    # A stored key must never be sent to a new address.
    if not req.api_key and url != row.base_url:
        raise HTTPException(400, "Enter the API key when adding or changing the URL")
    if db.query(Provider).filter(Provider.name == req.name, Provider.id != row.id).first():
        raise HTTPException(409, "Name already used")
    row.name, row.base_url, row.enabled = req.name, url, req.enabled
    if req.api_key:
        row.key_encrypted = cipher().encrypt(req.api_key.encode()).decode()
    db.add(row)
    db.flush()
    m.audit(db, f"provider_saved:{row.id}", me.id)
    return {"id": row.id}


@router.post("/admin/providers")
def add_provider(req: ProviderBody, me=Depends(manage), db: Session = Depends(m.get_db)):
    return save_provider(db, me, Provider(id=None, base_url=""), req)


@router.put("/admin/providers/{pid}")
def edit_provider(pid: int, req: ProviderBody, me=Depends(manage), db: Session = Depends(m.get_db)):
    return save_provider(db, me, get_or_404(db, Provider, pid), req)


@router.delete("/admin/providers/{pid}")
def delete_provider(pid: int, me=Depends(manage), db: Session = Depends(m.get_db)):
    row = get_or_404(db, Provider, pid)
    mine = [x for (x,) in db.query(AIModel.model_id).filter_by(provider_id=pid)]
    db.query(AIModel).filter(AIModel.fallback.in_(mine)).update({"fallback": None}, synchronize_session=False)
    db.query(AIModel).filter_by(provider_id=pid).delete()
    db.delete(row)
    m.audit(db, f"provider_deleted:{pid}", me.id)
    return {"success": True}


@router.post("/admin/providers/{pid}/check")
def health(pid: int, _=Depends(manage), db: Session = Depends(m.get_db)):
    if free_only():
        raise HTTPException(409, "External provider checks are disabled in free-only mode")
    row = get_or_404(db, Provider, pid)
    check_url(row.base_url)
    key = cipher().decrypt(row.key_encrypted.encode()).decode()
    try:
        code = httpx.get(row.base_url + "/models", headers={"Authorization": "Bearer " + key}, timeout=15).status_code
        row.last_status = "ok" if code == 200 else f"HTTP {code}"
    except httpx.HTTPError:
        row.last_status = "unreachable"
    db.commit()
    return {"status": row.last_status}


def save_model(db, me, row, req):
    get_or_404(db, Provider, req.provider_id)
    if db.query(AIModel).filter(AIModel.model_id == req.model_id, AIModel.id != row.id).first():
        raise HTTPException(409, "Model already exists")
    if req.fallback and (req.fallback == req.model_id or not db.query(AIModel).filter_by(model_id=req.fallback).first()):
        raise HTTPException(400, "Fallback must be another registered model")
    for field, value in req.model_dump().items():
        setattr(row, field, value)
    db.add(row)
    m.audit(db, f"model_saved:{req.model_id}"[:50], me.id)
    return {"success": True}


@router.post("/admin/models")
def add_model(req: ModelBody, me=Depends(manage), db: Session = Depends(m.get_db)):
    return save_model(db, me, AIModel(id=None), req)


@router.put("/admin/models/{mid}")
def edit_model(mid: int, req: ModelBody, me=Depends(manage), db: Session = Depends(m.get_db)):
    row = get_or_404(db, AIModel, mid)
    if req.model_id != row.model_id:
        raise HTTPException(400, "Model ID cannot be renamed")
    return save_model(db, me, row, req)


@router.delete("/admin/models/{mid}")
def delete_model(mid: int, me=Depends(manage), db: Session = Depends(m.get_db)):
    row = get_or_404(db, AIModel, mid)
    db.query(AIModel).filter_by(fallback=row.model_id).update({"fallback": None})
    db.delete(row)
    m.audit(db, f"model_deleted:{mid}", me.id)
    return {"success": True}
