"""Readiness for load balancers and a detailed status for administrators."""
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import main as m, providers, rbac, vector, worker

router = APIRouter()


def check(fn):
    try:
        fn()
        return "ok"
    except Exception:
        return "unavailable"  # details may contain connection strings


def redis_ping():
    from redis import Redis
    Redis.from_url(worker.url, socket_timeout=1, socket_connect_timeout=1).ping()


def basics(db):
    return {"database": check(lambda: db.execute(text("SELECT 1"))),
            "redis": check(redis_ping) if worker.enabled() else "not configured"}


@router.get("/health/ready")
def ready(db: Session = Depends(m.get_db)):
    state = basics(db)
    status = "unhealthy" if state["database"] != "ok" else "degraded" if state["redis"] == "unavailable" else "ready"
    return JSONResponse({"status": status, **state}, 503 if status == "unhealthy" else 200)


@router.get("/admin/health")
def detail(_=Depends(rbac.require("analytics.read")), db: Session = Depends(m.get_db)):
    def workers():
        if not worker.celery.control.ping(timeout=1):
            raise RuntimeError("no worker replied")
    return {**basics(db),
            "workers": check(workers) if worker.enabled() else "not configured",
            "vector_store": check(lambda: vector.client().get_collections()) if vector.enabled() else "not configured",
            "providers": [{"name": p.name, "enabled": p.enabled, "last_check": p.last_status}
                          for p in db.query(providers.Provider)]}
