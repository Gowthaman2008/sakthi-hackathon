"""Overview dashboard endpoint."""
from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import ModelRun, Workspace
from ..services.analytics_service import get_dashboard_summary

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("")
def dashboard(
    workspace_id: int = Query(...),
    from_date: date | None = Query(None, alias="from"),
    to_date: date | None = Query(None, alias="to"),
    product: str | None = Query(None),
    line: str | None = Query(None),
    db: Session = Depends(get_db),
):
    ws = db.get(Workspace, workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found.")

    active_model = db.scalar(
        select(ModelRun)
        .where(ModelRun.workspace_id == workspace_id, ModelRun.status == "active")
        .order_by(ModelRun.id.desc())
    )
    summary = get_dashboard_summary(db, workspace_id, from_date, to_date, product, line)
    return {
        "workspace_id": ws.id,
        "workspace_name": ws.name,
        "data_origin": ws.data_origin,
        "environment": "cloud" if settings.is_vercel else "local",
        "model_version": f"run-{active_model.id} ({active_model.algorithm})" if active_model else "none",
        **summary,
    }
