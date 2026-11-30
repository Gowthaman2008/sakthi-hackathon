"""Complaints CRUD and TF-IDF text classification endpoints."""
from datetime import date
import uuid
import joblib
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..ml.text_classifier import classify_text, train_text_classifier
from ..models import AuditEvent, Batch, Complaint, Customer, Product, Workspace
from ..schemas import ClassifyRequest, ComplaintCreate, ComplaintPatch

router = APIRouter(tags=["complaints"])
_TEXT_CLF_CACHE: dict[str, object] = {}


@router.get("/api/complaints")
def list_complaints(
    workspace_id: int = Query(...),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    search: str | None = Query(None),
    category: str | None = Query(None),
    severity: str | None = Query(None),
    product: str | None = Query(None),
    verified: bool | None = Query(None),
    from_date: date | None = Query(None, alias="from"),
    to_date: date | None = Query(None, alias="to"),
    db: Session = Depends(get_db),
):
    ws = db.get(Workspace, workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found.")

    base = (
        select(
            Complaint,
            Product.code.label("product_code"),
            Customer.pseudonymous_code.label("customer_code"),
            Batch.external_batch_id.label("external_batch_id"),
            Batch.line_id.label("line_id"),
        )
        .join(Product, Complaint.product_id == Product.id)
        .join(Customer, Complaint.customer_id == Customer.id)
        .outerjoin(Batch, Complaint.batch_id == Batch.id)
        .where(Complaint.workspace_id == workspace_id)
    )
    if search:
        like = f"%{search.strip()}%"
        base = base.where(
            or_(
                Complaint.external_complaint_id.ilike(like),
                Complaint.complaint_text.ilike(like),
                Complaint.suspected_root_cause.ilike(like),
            )
        )
    if category:
        base = base.where(Complaint.category == category)
    if severity:
        base = base.where(Complaint.severity == severity)
    if product:
        base = base.where(Product.code == product)
    if verified is not None:
        base = base.where(Complaint.root_cause_verified == verified)
    if from_date:
        base = base.where(Complaint.complaint_date >= from_date)
    if to_date:
        base = base.where(Complaint.complaint_date <= to_date)

    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.execute(
        base.order_by(Complaint.complaint_date.desc(), Complaint.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    items = []
    for comp, prod_code, cust_code, ext_bid, line_id in rows:
        items.append(
            {
                "id": comp.id,
                "external_complaint_id": comp.external_complaint_id,
                "batch_id": comp.batch_id,
                "external_batch_id": ext_bid,
                "line_id": line_id,
                "complaint_date": comp.complaint_date.isoformat(),
                "customer_code": cust_code,
                "product_code": prod_code,
                "category": comp.category,
                "complaint_text": comp.complaint_text,
                "severity": comp.severity,
                "suspected_root_cause": comp.suspected_root_cause,
                "root_cause_verified": comp.root_cause_verified,
                "corrective_action": comp.corrective_action,
                "action_effectiveness": comp.action_effectiveness,
                "closed_date": comp.closed_date.isoformat() if comp.closed_date else None,
            }
        )

    return {
        "data_origin": ws.data_origin,
        "total": int(total),
        "page": page,
        "page_size": page_size,
        "items": items,
    }


@router.post("/api/complaints", status_code=201)
def create_complaint(payload: ComplaintCreate, db: Session = Depends(get_db)):
    ws = db.get(Workspace, payload.workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found.")

    ext_id = payload.external_complaint_id or f"CMP-{uuid.uuid4().hex[:8].upper()}"
    dup = db.scalar(
        select(Complaint).where(
            Complaint.workspace_id == payload.workspace_id,
            Complaint.external_complaint_id == ext_id,
        )
    )
    if dup:
        raise HTTPException(status_code=409, detail=f"Complaint '{ext_id}' already exists.")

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

    batch_obj = None
    if payload.batch_external_id:
        batch_obj = db.scalar(
            select(Batch).where(
                Batch.workspace_id == payload.workspace_id,
                Batch.external_batch_id == payload.batch_external_id,
            )
        )
        if not batch_obj:
            raise HTTPException(status_code=404, detail=f"Linked batch '{payload.batch_external_id}' not found.")
        if batch_obj.dispatch_date and payload.complaint_date < batch_obj.dispatch_date:
            raise HTTPException(status_code=422, detail="complaint_date cannot precede batch dispatch_date.")

    comp = Complaint(
        workspace_id=payload.workspace_id,
        external_complaint_id=ext_id,
        batch_id=batch_obj.id if batch_obj else None,
        complaint_date=payload.complaint_date,
        customer_id=cust.id,
        product_id=prod.id,
        category=payload.category,
        complaint_text=payload.complaint_text,
        severity=payload.severity,
        suspected_root_cause=payload.suspected_root_cause,
        root_cause_verified=payload.root_cause_verified,
        corrective_action=payload.corrective_action,
        action_effectiveness=payload.action_effectiveness,
        closed_date=payload.closed_date,
    )
    db.add(comp)
    db.flush()
    db.add(
        AuditEvent(
            workspace_id=payload.workspace_id,
            actor="qa_demo_user",
            event_type="COMPLAINT_CREATED",
            entity_id=str(comp.id),
            details_json={"external_complaint_id": ext_id, "category": payload.category},
        )
    )
    db.commit()
    db.refresh(comp)
    return {
        "id": comp.id,
        "external_complaint_id": comp.external_complaint_id,
        "category": comp.category,
        "complaint_date": comp.complaint_date.isoformat(),
    }


@router.patch("/api/complaints/{complaint_id}")
def update_complaint(complaint_id: int, payload: ComplaintPatch, db: Session = Depends(get_db)):
    comp = db.get(Complaint, complaint_id)
    if not comp:
        raise HTTPException(status_code=404, detail="Complaint not found.")

    changes = payload.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(comp, k, v)

    db.add(
        AuditEvent(
            workspace_id=comp.workspace_id,
            actor="qa_demo_user",
            event_type="COMPLAINT_UPDATED",
            entity_id=str(comp.id),
            details_json=changes,
        )
    )
    db.commit()
    db.refresh(comp)
    return {"id": comp.id, "category": comp.category, "root_cause_verified": comp.root_cause_verified}


@router.post("/api/classify")
def classify_complaint_text(payload: ClassifyRequest, db: Session = Depends(get_db)):
    ws = db.get(Workspace, payload.workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found.")

    clf_path = settings.models_dir / f"text_classifier_ws{ws.id}.joblib"
    if not clf_path.exists():
        clf_path = settings.models_dir / "text_classifier_ws1.joblib"

    if clf_path.exists():
        key = str(clf_path.resolve())
        if key not in _TEXT_CLF_CACHE:
            _TEXT_CLF_CACHE[key] = joblib.load(clf_path)
        pipe = _TEXT_CLF_CACHE[key]
    else:
        # Train on the fly in memory from workspace complaints if no bundled artifact exists
        import pandas as pd

        rows = db.execute(
            select(Complaint.complaint_text, Complaint.category).where(Complaint.workspace_id == ws.id)
        ).all()
        if len(rows) < 10:
            raise HTTPException(status_code=503, detail="Insufficient labeled complaints in workspace to classify text.")
        df = pd.DataFrame(rows, columns=["complaint_text", "category"])
        pipe, _ = train_text_classifier(df, save_path=None if settings.is_vercel else clf_path)

    return classify_text(pipe, payload.complaint_text)
