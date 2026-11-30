"""Batches CRUD endpoints (with draft/unlabeled batch support)."""
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Alert, AuditEvent, Batch, Customer, Prediction, Product, Workspace
from ..schemas import BatchCreate, BatchPatch

router = APIRouter(prefix="/api/batches", tags=["batches"])


@router.get("")
def list_batches(
    workspace_id: int = Query(...),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    product: str | None = Query(None),
    line: str | None = Query(None),
    db: Session = Depends(get_db),
):
    ws = db.get(Workspace, workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found.")

    base = (
        select(Batch, Product.code.label("product_code"), Customer.pseudonymous_code.label("customer_code"))
        .join(Product, Batch.product_id == Product.id)
        .join(Customer, Batch.customer_id == Customer.id)
        .where(Batch.workspace_id == workspace_id)
    )
    if product:
        base = base.where(Product.code == product)
    if line:
        base = base.where(Batch.line_id == line)

    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.execute(
        base.order_by(Batch.dispatch_date.desc().nulls_first(), Batch.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    items = [
        {
            "id": b.id,
            "external_batch_id": b.external_batch_id,
            "product_code": prod_code,
            "customer_code": cust_code,
            "line_id": b.line_id,
            "supplier_id": b.supplier_id,
            "shift": b.shift,
            "dispatch_date": b.dispatch_date.isoformat() if b.dispatch_date else None,
            "units_dispatched": b.units_dispatched,
            "temp_deviation_z": b.temp_deviation_z,
            "moisture_deviation_z": b.moisture_deviation_z,
            "weight_deviation_pct": b.weight_deviation_pct,
            "seal_defect_pct": b.seal_defect_pct,
            "storage_days": b.storage_days,
            "test_result": b.test_result,
            "observation_end": b.observation_end.isoformat() if b.observation_end else None,
            "complaint_within_30d": b.complaint_within_30d,
        }
        for b, prod_code, cust_code in rows
    ]
    return {"data_origin": ws.data_origin, "total": int(total), "page": page, "page_size": page_size, "items": items}


@router.post("", status_code=201)
def create_batch(payload: BatchCreate, db: Session = Depends(get_db)):
    ws = db.get(Workspace, payload.workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found.")

    dup = db.scalar(
        select(Batch).where(
            Batch.workspace_id == payload.workspace_id,
            Batch.external_batch_id == payload.external_batch_id,
        )
    )
    if dup:
        raise HTTPException(status_code=409, detail="Batch ID already exists in workspace.")

    prod = db.scalar(
        select(Product).where(Product.workspace_id == payload.workspace_id, Product.code == payload.product_code)
    )
    if not prod:
        prod = Product(workspace_id=payload.workspace_id, code=payload.product_code, name=f"Product {payload.product_code}")
        db.add(prod)
        db.flush()

    cust = db.scalar(
        select(Customer).where(
            Customer.workspace_id == payload.workspace_id, Customer.pseudonymous_code == payload.customer_code
        )
    )
    if not cust:
        cust = Customer(workspace_id=payload.workspace_id, pseudonymous_code=payload.customer_code)
        db.add(cust)
        db.flush()

    obs_end = (payload.dispatch_date + timedelta(days=30)) if payload.dispatch_date else None
    # New batch without completed 30-day follow-up stays unlabeled (None), never filled as 0
    b = Batch(
        workspace_id=payload.workspace_id,
        external_batch_id=payload.external_batch_id,
        product_id=prod.id,
        customer_id=cust.id,
        line_id=payload.line_id,
        supplier_id=payload.supplier_id,
        shift=payload.shift,
        dispatch_date=payload.dispatch_date,
        units_dispatched=payload.units_dispatched,
        temp_deviation_z=payload.temp_deviation_z,
        moisture_deviation_z=payload.moisture_deviation_z,
        weight_deviation_pct=payload.weight_deviation_pct,
        seal_defect_pct=payload.seal_defect_pct,
        storage_days=payload.storage_days,
        test_result=payload.test_result,
        observation_end=obs_end,
        complaint_within_30d=None,
    )
    db.add(b)
    db.flush()
    db.add(
        AuditEvent(
            workspace_id=payload.workspace_id,
            actor="qa_demo_user",
            event_type="BATCH_CREATED",
            entity_id=str(b.id),
            details_json={"external_batch_id": payload.external_batch_id},
        )
    )
    db.commit()
    db.refresh(b)
    return {"id": b.id, "external_batch_id": b.external_batch_id, "complaint_within_30d": b.complaint_within_30d}


@router.patch("/{batch_id}")
def update_batch(batch_id: int, payload: BatchPatch, db: Session = Depends(get_db)):
    b = db.get(Batch, batch_id)
    if not b:
        raise HTTPException(status_code=404, detail="Batch not found.")

    # Guard: unresolved high-risk batches cannot be marked as PASS / approved without QA review
    if payload.test_result == "PASS":
        unresolved_alert = db.scalar(
            select(Alert)
            .join(Prediction, Alert.prediction_id == Prediction.id)
            .where(
                Prediction.batch_id == b.id,
                Alert.state == "open",
            )
        )
        if unresolved_alert:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Unresolved high-risk alert #{unresolved_alert.id} exists for batch '{b.external_batch_id}'. "
                    "Authorized QA review (acknowledge/resolve alert) is required before approving dispatch."
                ),
            )

    changes = payload.model_dump(exclude_unset=True, exclude={"qa_reviewer"})
    for k, v in changes.items():
        setattr(b, k, v)
    if "dispatch_date" in changes and b.dispatch_date is not None:
        b.observation_end = b.dispatch_date + timedelta(days=30)

    db.add(
        AuditEvent(
            workspace_id=b.workspace_id,
            actor=payload.qa_reviewer or "qa_demo_user",
            event_type="BATCH_UPDATED",
            entity_id=str(b.id),
            details_json={k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in changes.items()},
        )
    )
    db.commit()
    db.refresh(b)
    return {
        "id": b.id,
        "external_batch_id": b.external_batch_id,
        "test_result": b.test_result,
        "dispatch_date": b.dispatch_date.isoformat() if b.dispatch_date else None,
        "complaint_within_30d": b.complaint_within_30d,
    }
