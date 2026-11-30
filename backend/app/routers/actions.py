"""Corrective & Preventive Actions (CAPA) workflow endpoints."""
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Action, Alert, AuditEvent, Complaint, Workspace
from ..schemas import ActionCreate, ActionEffectivenessReview, ActionPatch

router = APIRouter(prefix="/api/actions", tags=["actions"])


@router.get("")
def list_actions(
    workspace_id: int = Query(...),
    status: str | None = Query(None),
    db: Session = Depends(get_db),
):
    ws = db.get(Workspace, workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found.")

    stmt = select(Action).where(Action.workspace_id == workspace_id)
    if status:
        stmt = stmt.where(Action.status == status)
    actions = list(db.scalars(stmt.order_by(Action.id.desc())).all())
    return {
        "data_origin": ws.data_origin,
        "items": [
            {
                "id": a.id,
                "alert_id": a.alert_id,
                "complaint_id": a.complaint_id,
                "owner": a.owner,
                "due_date": a.due_date.isoformat() if a.due_date else None,
                "type": a.type,
                "recommendation": a.recommendation,
                "evidence_json": a.evidence_json,
                "status": a.status,
                "qa_decision": a.qa_decision,
                "completed_at": a.completed_at.isoformat() if a.completed_at else None,
                "effectiveness": a.effectiveness,
                "effectiveness_checked_at": a.effectiveness_checked_at.isoformat() if a.effectiveness_checked_at else None,
                "notes": a.notes,
            }
            for a in actions
        ],
    }


@router.post("", status_code=201)
def create_action(payload: ActionCreate, db: Session = Depends(get_db)):
    ws = db.get(Workspace, payload.workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found.")
    if payload.alert_id is not None and not db.get(Alert, payload.alert_id):
        raise HTTPException(status_code=404, detail="Linked alert not found.")
    if payload.complaint_id is not None and not db.get(Complaint, payload.complaint_id):
        raise HTTPException(status_code=404, detail="Linked complaint not found.")

    action = Action(
        workspace_id=payload.workspace_id,
        alert_id=payload.alert_id,
        complaint_id=payload.complaint_id,
        owner=payload.owner,
        due_date=payload.due_date,
        type=payload.type,
        recommendation=payload.recommendation,
        evidence_json=payload.evidence_json,
        status="pending",
        notes=payload.notes,
    )
    db.add(action)
    db.flush()
    db.add(
        AuditEvent(
            workspace_id=payload.workspace_id,
            actor="qa_demo_user",
            event_type="ACTION_CREATED",
            entity_id=str(action.id),
            details_json={"owner": payload.owner, "type": payload.type},
        )
    )
    db.commit()
    db.refresh(action)
    return {"id": action.id, "status": action.status, "owner": action.owner}


@router.patch("/{action_id}")
def update_action(action_id: int, payload: ActionPatch, db: Session = Depends(get_db)):
    action = db.get(Action, action_id)
    if not action:
        raise HTTPException(status_code=404, detail="Action not found.")

    if payload.status == "rejected" and not (payload.notes or action.notes):
        raise HTTPException(status_code=422, detail="Rejection requires a reason in notes.")
    if payload.status == "completed" and action.status not in ("qa_approved", "in_progress", "completed"):
        raise HTTPException(
            status_code=422,
            detail="Action must be QA-approved or in progress before marking completed.",
        )

    changes = payload.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(action, k, v)

    if payload.status == "completed":
        action.completed_at = datetime.now(timezone.utc)
    if payload.status == "qa_approved" and not action.qa_decision:
        action.qa_decision = "approved"
    if payload.status == "rejected" and not action.qa_decision:
        action.qa_decision = "rejected"

    db.add(
        AuditEvent(
            workspace_id=action.workspace_id,
            actor="qa_demo_user",
            event_type="ACTION_UPDATED",
            entity_id=str(action.id),
            details_json=changes,
        )
    )
    db.commit()
    db.refresh(action)
    return {"id": action.id, "status": action.status, "qa_decision": action.qa_decision}


@router.post("/{action_id}/review-effectiveness")
def review_effectiveness(action_id: int, payload: ActionEffectivenessReview, db: Session = Depends(get_db)):
    action = db.get(Action, action_id)
    if not action:
        raise HTTPException(status_code=404, detail="Action not found.")
    if action.status not in ("completed", "effectiveness_reviewed"):
        raise HTTPException(status_code=422, detail="Action must be completed before effectiveness review.")

    now = datetime.now(timezone.utc)
    action.effectiveness = payload.effectiveness
    action.effectiveness_checked_at = now
    action.status = "effectiveness_reviewed"
    if payload.notes:
        action.notes = (action.notes + "\n" + payload.notes).strip()

    db.add(
        AuditEvent(
            workspace_id=action.workspace_id,
            actor=payload.actor,
            event_type="ACTION_EFFECTIVENESS_REVIEWED",
            entity_id=str(action.id),
            details_json={"effectiveness": payload.effectiveness, "notes": payload.notes},
        )
    )
    db.commit()
    db.refresh(action)
    return {"id": action.id, "status": action.status, "effectiveness": action.effectiveness}
