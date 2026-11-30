"""Health and readiness endpoints."""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import text, select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import ModelRun, Workspace

router = APIRouter(tags=["health"])


@router.get("/api/health")
def health(request: Request):
    return {
        "status": "ok",
        "service": "ZeroDefect AI API",
        "vercel": settings.is_vercel,
        "postgres_configured": settings.has_configured_postgres,
        "db_init_error": getattr(request.app.state, "db_init_error", None),
    }


@router.get("/api/readiness")
def readiness(request: Request, db: Session = Depends(get_db)):
    if settings.is_vercel and not settings.has_configured_postgres:
        raise HTTPException(
            status_code=503,
            detail="DATABASE_URL is not configured in Vercel environment variables. Connect Neon PostgreSQL and redeploy.",
        )

    init_err = getattr(request.app.state, "db_init_error", None)
    if init_err:
        raise HTTPException(status_code=503, detail=f"Database initialization failed: {init_err}")

    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database unavailable: {exc}")

    ws_count = len(db.scalars(select(Workspace.id)).all())
    active_models = len(db.scalars(select(ModelRun.id).where(ModelRun.status == "active")).all())
    return {
        "status": "ready",
        "database": "connected",
        "workspaces": ws_count,
        "active_models": active_models,
    }
