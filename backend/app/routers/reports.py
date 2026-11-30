"""Sanitized CSV report export endpoint."""
import csv
import io
from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Batch, Complaint, Customer, Product, Workspace
from ..security.sanitize import neutralize_csv_cell

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.get("/export")
def export_report(
    workspace_id: int = Query(...),
    format: str = Query("csv", pattern="^csv$"),
    from_date: date | None = Query(None, alias="from"),
    to_date: date | None = Query(None, alias="to"),
    product: str | None = Query(None),
    db: Session = Depends(get_db),
):
    ws = db.get(Workspace, workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found.")

    stmt = (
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
    if from_date:
        stmt = stmt.where(Complaint.complaint_date >= from_date)
    if to_date:
        stmt = stmt.where(Complaint.complaint_date <= to_date)
    if product:
        stmt = stmt.where(Product.code == product)

    rows = db.execute(stmt.order_by(Complaint.complaint_date.desc()).limit(10000)).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "data_origin_notice",
            "complaint_id",
            "batch_id",
            "complaint_date",
            "product_id",
            "customer_id",
            "line_id",
            "category",
            "severity",
            "suspected_root_cause",
            "root_cause_verified",
            "corrective_action",
            "action_effectiveness",
            "complaint_text",
        ]
    )
    origin_label = "SYNTHETIC DEMO DATA" if ws.data_origin == "SYNTHETIC" else "REAL"
    for comp, prod_code, cust_code, ext_bid, line_id in rows:
        writer.writerow(
            [
                origin_label,
                neutralize_csv_cell(comp.external_complaint_id),
                neutralize_csv_cell(ext_bid or ""),
                comp.complaint_date.isoformat(),
                neutralize_csv_cell(prod_code),
                neutralize_csv_cell(cust_code),
                neutralize_csv_cell(line_id or ""),
                neutralize_csv_cell(comp.category),
                neutralize_csv_cell(comp.severity),
                neutralize_csv_cell(comp.suspected_root_cause),
                "1" if comp.root_cause_verified else "0",
                neutralize_csv_cell(comp.corrective_action),
                neutralize_csv_cell(comp.action_effectiveness),
                neutralize_csv_cell(comp.complaint_text),
            ]
        )

    return PlainTextResponse(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="zerodefect_{ws.data_origin.lower()}_report.csv"'},
    )
