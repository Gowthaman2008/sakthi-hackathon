"""Analytics endpoints: Pareto, trends, recurrence, root causes, and text clusters."""
from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..ml.text_classifier import cluster_complaint_texts
from ..models import Complaint, Workspace
from ..services.analytics_service import get_pareto, get_recurrence_and_root_causes, get_trends

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


def _require_ws(db: Session, workspace_id: int) -> Workspace:
    ws = db.get(Workspace, workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found.")
    return ws


@router.get("/pareto")
def pareto(
    workspace_id: int = Query(...),
    group_by: str = Query("category", pattern="^(category|product|line|customer)$"),
    from_date: date | None = Query(None, alias="from"),
    to_date: date | None = Query(None, alias="to"),
    product: str | None = Query(None),
    line: str | None = Query(None),
    db: Session = Depends(get_db),
):
    ws = _require_ws(db, workspace_id)
    data = get_pareto(db, workspace_id, group_by, from_date, to_date, product, line)
    return {"data_origin": ws.data_origin, **data}


@router.get("/trends")
def trends(
    workspace_id: int = Query(...),
    from_date: date | None = Query(None, alias="from"),
    to_date: date | None = Query(None, alias="to"),
    product: str | None = Query(None),
    line: str | None = Query(None),
    db: Session = Depends(get_db),
):
    ws = _require_ws(db, workspace_id)
    data = get_trends(db, workspace_id, from_date, to_date, product, line)
    return {"data_origin": ws.data_origin, **data}


@router.get("/recurrence")
def recurrence(
    workspace_id: int = Query(...),
    from_date: date | None = Query(None, alias="from"),
    to_date: date | None = Query(None, alias="to"),
    product: str | None = Query(None),
    line: str | None = Query(None),
    category: str | None = Query(None),
    db: Session = Depends(get_db),
):
    ws = _require_ws(db, workspace_id)
    data = get_recurrence_and_root_causes(db, workspace_id, from_date, to_date, product, line, category)
    return {"data_origin": ws.data_origin, **data}


@router.get("/root-causes")
def root_causes(
    workspace_id: int = Query(...),
    from_date: date | None = Query(None, alias="from"),
    to_date: date | None = Query(None, alias="to"),
    product: str | None = Query(None),
    line: str | None = Query(None),
    category: str | None = Query(None),
    db: Session = Depends(get_db),
):
    ws = _require_ws(db, workspace_id)
    data = get_recurrence_and_root_causes(db, workspace_id, from_date, to_date, product, line, category)
    return {"data_origin": ws.data_origin, **data}


@router.get("/clusters")
def clusters(
    workspace_id: int = Query(...),
    n_clusters: int = Query(5, ge=2, le=10),
    db: Session = Depends(get_db),
):
    ws = _require_ws(db, workspace_id)
    texts = list(
        db.scalars(
            select(Complaint.complaint_text).where(Complaint.workspace_id == workspace_id).limit(2000)
        ).all()
    )
    return {
        "data_origin": ws.data_origin,
        "clusters": cluster_complaint_texts(texts, n_clusters=n_clusters),
    }
