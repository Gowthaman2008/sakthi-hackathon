"""Health and readiness endpoints."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ModelRun, Workspace

router = APIRouter(tags=["health"])


@router.get("/api/health")
def health():
    return {"status": "ok", "service": "ZeroDefect AI API"}


@router.get("/api/readiness")
def readiness(db: Session = Depends(get_db)):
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
