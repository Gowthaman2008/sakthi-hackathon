"""Audit trail endpoint."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import AuditEvent, Workspace

router = APIRouter(prefix="/api/audit", tags=["audit"])


@router.get("")
def list_audit_events(
    workspace_id: int = Query(...),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    ws = db.get(Workspace, workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found.")

    events = list(
        db.scalars(
            select(AuditEvent)
            .where(AuditEvent.workspace_id == workspace_id)
            .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
            .limit(limit)
        ).all()
    )
    return {
        "data_origin": ws.data_origin,
        "items": [
            {
                "id": e.id,
                "actor": e.actor,
                "event_type": e.event_type,
                "entity_id": e.entity_id,
                "details": e.details_json,
                "created_at": e.created_at.isoformat(),
            }
            for e in events
        ],
    }
