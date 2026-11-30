"""Alerts listing and state transition (open -> acknowledged -> resolved) with audit trail."""
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Alert, AuditEvent, Workspace
from ..schemas import AlertPatch

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


@router.get("")
def list_alerts(
    workspace_id: int = Query(...),
    state: str | None = Query(None),
    db: Session = Depends(get_db),
):
    ws = db.get(Workspace, workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found.")

    stmt = select(Alert).where(Alert.workspace_id == workspace_id)
    if state:
        stmt = stmt.where(Alert.state == state)
    alerts = list(db.scalars(stmt.order_by(Alert.created_at.desc(), Alert.id.desc())).all())
    return {
        "data_origin": ws.data_origin,
        "items": [
            {
                "id": a.id,
                "prediction_id": a.prediction_id,
                "type": a.type,
                "severity": a.severity,
                "title": a.title,
                "message": a.message,
                "state": a.state,
                "created_at": a.created_at.isoformat(),
                "acknowledged_at": a.acknowledged_at.isoformat() if a.acknowledged_at else None,
                "acknowledged_by": a.acknowledged_by,
                "resolved_at": a.resolved_at.isoformat() if a.resolved_at else None,
            }
            for a in alerts
        ],
    }


@router.patch("/{alert_id}")
def update_alert(alert_id: int, payload: AlertPatch, db: Session = Depends(get_db)):
    alert = db.get(Alert, alert_id)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found.")

    now = datetime.now(timezone.utc)
    alert.state = payload.state
    if payload.state == "acknowledged":
        alert.acknowledged_at = now
        alert.acknowledged_by = payload.acknowledged_by or "qa_demo_user"
    elif payload.state == "resolved":
        if not alert.acknowledged_at:
            alert.acknowledged_at = now
            alert.acknowledged_by = payload.acknowledged_by or "qa_demo_user"
        alert.resolved_at = now

    db.add(
        AuditEvent(
            workspace_id=alert.workspace_id,
            actor=payload.acknowledged_by or "qa_demo_user",
            event_type="ALERT_UPDATED",
            entity_id=str(alert.id),
            details_json={"state": payload.state},
        )
    )
    db.commit()
    db.refresh(alert)
    return {"id": alert.id, "state": alert.state, "acknowledged_by": alert.acknowledged_by}
