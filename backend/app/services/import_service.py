"""CSV/XLSX import preview, row-level validation, error CSV generation, and transactional commit."""
from __future__ import annotations

import csv
import io
import json
from datetime import date, datetime
from typing import Any

import openpyxl
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AuditEvent, Batch, Complaint, Customer, ImportJob, Product
from ..schemas import VALID_CATEGORIES, VALID_EFFECTIVENESS, VALID_SEVERITIES
from ..security.sanitize import neutralize_csv_cell, sanitize_filename


BATCH_REQUIRED = {
    "batch_id",
    "product_id",
    "customer_id",
    "line_id",
    "supplier_id",
    "shift",
    "units_dispatched",
    "temp_deviation_z",
    "moisture_deviation_z",
    "weight_deviation_pct",
    "seal_defect_pct",
    "storage_days",
    "test_result",
}

COMPLAINT_REQUIRED = {
    "complaint_id",
    "complaint_date",
    "customer_id",
    "product_id",
    "category",
    "complaint_text",
    "severity",
}


def parse_uploaded_file(filename: str, content: bytes, max_rows: int = 50000) -> tuple[list[str], list[dict[str, Any]]]:
    """Parse CSV or XLSX safely without formula execution."""
    clean_name = sanitize_filename(filename).lower()
    if clean_name.endswith(".csv"):
        text = content.decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        headers = list(reader.fieldnames or [])
        rows = []
        for idx, row in enumerate(reader):
            if idx >= max_rows:
                raise ValueError(f"Row count exceeds maximum allowed ({max_rows}).")
            rows.append({str(k).strip(): (v.strip() if isinstance(v, str) else v) for k, v in row.items() if k is not None})
        return headers, rows

    if clean_name.endswith(".xlsx"):
        wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        ws = wb.active
        row_iter = ws.iter_rows(values_only=True)
        try:
            raw_headers = next(row_iter)
        except StopIteration:
            return [], []
        headers = [str(h).strip() if h is not None else "" for h in raw_headers]
        rows = []
        for idx, values in enumerate(row_iter):
            if idx >= max_rows:
                raise ValueError(f"Row count exceeds maximum allowed ({max_rows}).")
            row_dict = {}
            for h, val in zip(headers, values):
                if h:
                    row_dict[h] = val.strip() if isinstance(val, str) else val
            if any(v is not None and str(v) != "" for v in row_dict.values()):
                rows.append(row_dict)
        wb.close()
        return headers, rows

    raise ValueError("Unsupported file format. Only .csv and .xlsx files are accepted.")


def _parse_iso_date(val: Any) -> date | None:
    if val is None or str(val).strip() == "":
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    return date.fromisoformat(str(val).strip()[:10])


def preview_import(
    db: Session,
    workspace_id: int,
    filename: str,
    dataset_type: str,
    headers: list[str],
    rows: list[dict[str, Any]],
    column_mapping: dict[str, str] | None = None,
) -> ImportJob:
    """Validate all rows without mutating target tables; persist ImportJob preview."""
    mapping = column_mapping or {}
    mapped_rows: list[dict[str, Any]] = []
    for r in rows:
        mr = {}
        for k, v in r.items():
            target_col = mapping.get(k, k)
            mr[target_col] = v
        mapped_rows.append(mr)

    valid_rows: list[dict[str, Any]] = []
    error_rows: list[dict[str, Any]] = []

    if dataset_type == "batches":
        existing_ids = set(
            db.scalars(select(Batch.external_batch_id).where(Batch.workspace_id == workspace_id)).all()
        )
        seen_in_file: set[str] = set()

        for row_num, r in enumerate(mapped_rows, start=1):
            errs: list[str] = []
            for req in BATCH_REQUIRED:
                if r.get(req) is None or str(r.get(req)).strip() == "":
                    errs.append(f"Missing required field '{req}'")
            bid = str(r.get("batch_id", "")).strip()
            if bid in seen_in_file:
                errs.append(f"Duplicate batch_id '{bid}' in file")
            if bid in existing_ids:
                errs.append(f"Batch '{bid}' already exists in workspace")
            seen_in_file.add(bid)

            if str(r.get("shift", "")) not in ("A", "B", "C"):
                errs.append("Invalid shift (must be A, B, or C)")
            if str(r.get("test_result", "")) not in ("PASS", "REVIEW"):
                errs.append("Invalid test_result (must be PASS or REVIEW)")

            try:
                units = int(float(r.get("units_dispatched", 0)))
                if units <= 0:
                    errs.append("units_dispatched must be > 0")
            except (TypeError, ValueError):
                errs.append("Invalid units_dispatched")
                units = 0

            try:
                temp_z = float(r.get("temp_deviation_z"))
                moist_z = float(r.get("moisture_deviation_z"))
                weight_pct = float(r.get("weight_deviation_pct"))
                seal_pct = float(r.get("seal_defect_pct"))
                storage = int(float(r.get("storage_days")))
                if weight_pct < 0 or seal_pct < 0 or storage < 0:
                    errs.append("weight_deviation_pct, seal_defect_pct, and storage_days must be non-negative")
            except (TypeError, ValueError):
                errs.append("Invalid numeric deviation/storage value")
                temp_z = moist_z = weight_pct = seal_pct = 0.0
                storage = 0

            try:
                d_date = _parse_iso_date(r.get("dispatch_date"))
                obs_end = _parse_iso_date(r.get("observation_end"))
                if d_date and obs_end and obs_end < d_date:
                    errs.append("observation_end cannot be before dispatch_date")
            except ValueError:
                errs.append("Malformed dispatch_date or observation_end")
                d_date = obs_end = None

            raw_target = r.get("complaint_within_30d")
            target_val: int | None = None
            if raw_target is not None and str(raw_target).strip() != "":
                if str(raw_target).strip() in ("0", "1", "0.0", "1.0"):
                    target_val = int(float(raw_target))
                else:
                    errs.append("complaint_within_30d must be 0, 1, or blank")
            if target_val == 0 and obs_end is None:
                errs.append("Negative label (0) requires completed observation_end")

            if errs:
                error_rows.append({"row_number": row_num, "errors": "; ".join(errs), "raw": r})
            else:
                valid_rows.append(
                    {
                        "batch_id": bid,
                        "product_id": str(r["product_id"]).strip(),
                        "customer_id": str(r["customer_id"]).strip(),
                        "line_id": str(r["line_id"]).strip(),
                        "supplier_id": str(r["supplier_id"]).strip(),
                        "shift": str(r["shift"]).strip(),
                        "dispatch_date": d_date.isoformat() if d_date else None,
                        "units_dispatched": units,
                        "temp_deviation_z": temp_z,
                        "moisture_deviation_z": moist_z,
                        "weight_deviation_pct": weight_pct,
                        "seal_defect_pct": seal_pct,
                        "storage_days": storage,
                        "test_result": str(r["test_result"]).strip(),
                        "observation_end": obs_end.isoformat() if obs_end else None,
                        "complaint_within_30d": target_val,
                    }
                )

    elif dataset_type == "complaints":
        existing_cids = set(
            db.scalars(select(Complaint.external_complaint_id).where(Complaint.workspace_id == workspace_id)).all()
        )
        batches_by_ext = {
            b.external_batch_id: b
            for b in db.scalars(select(Batch).where(Batch.workspace_id == workspace_id)).all()
        }
        prod_by_id = {
            p.id: p.code for p in db.scalars(select(Product).where(Product.workspace_id == workspace_id)).all()
        }
        cust_by_id = {
            c.id: c.pseudonymous_code
            for c in db.scalars(select(Customer).where(Customer.workspace_id == workspace_id)).all()
        }
        seen_cids: set[str] = set()

        for row_num, r in enumerate(mapped_rows, start=1):
            errs = []
            for req in COMPLAINT_REQUIRED:
                if r.get(req) is None or str(r.get(req)).strip() == "":
                    errs.append(f"Missing required field '{req}'")
            cid = str(r.get("complaint_id", "")).strip()
            if cid in seen_cids:
                errs.append(f"Duplicate complaint_id '{cid}' in file")
            if cid in existing_cids:
                errs.append(f"Complaint '{cid}' already exists in workspace")
            seen_cids.add(cid)

            cat = str(r.get("category", "")).strip()
            if cat not in VALID_CATEGORIES:
                errs.append(f"Invalid category '{cat}'")
            sev = str(r.get("severity", "")).strip()
            if sev not in VALID_SEVERITIES:
                errs.append(f"Invalid severity '{sev}'")
            eff = str(r.get("action_effectiveness", "Pending") or "Pending").strip()
            if eff not in VALID_EFFECTIVENESS:
                errs.append(f"Invalid action_effectiveness '{eff}'")

            try:
                c_date = _parse_iso_date(r.get("complaint_date"))
                if c_date is None:
                    errs.append("complaint_date is required")
                closed_dt = _parse_iso_date(r.get("closed_date"))
                if c_date and closed_dt and closed_dt < c_date:
                    errs.append("closed_date cannot be before complaint_date")
            except ValueError:
                errs.append("Malformed complaint_date or closed_date")
                c_date = closed_dt = None

            ext_bid = str(r.get("batch_id", "") or "").strip()
            prod_code = str(r.get("product_id", "")).strip()
            cust_code = str(r.get("customer_id", "")).strip()
            if ext_bid:
                linked_b = batches_by_ext.get(ext_bid)
                if not linked_b:
                    errs.append(f"Broken FK: batch_id '{ext_bid}' not found in workspace")
                else:
                    if prod_by_id.get(linked_b.product_id) != prod_code:
                        errs.append(f"Mismatched product_id '{prod_code}' for batch '{ext_bid}'")
                    if cust_by_id.get(linked_b.customer_id) != cust_code:
                        errs.append(f"Mismatched customer_id '{cust_code}' for batch '{ext_bid}'")
                    if c_date and linked_b.dispatch_date and c_date < linked_b.dispatch_date:
                        errs.append("Impossible complaint_date before batch dispatch_date")

            if errs:
                error_rows.append({"row_number": row_num, "errors": "; ".join(errs), "raw": r})
            else:
                valid_rows.append(
                    {
                        "complaint_id": cid,
                        "batch_id": ext_bid or None,
                        "complaint_date": c_date.isoformat() if c_date else None,
                        "customer_id": cust_code,
                        "product_id": prod_code,
                        "category": cat,
                        "complaint_text": str(r.get("complaint_text", "")).strip(),
                        "severity": sev,
                        "suspected_root_cause": str(r.get("suspected_root_cause", "Under investigation") or "Under investigation").strip(),
                        "root_cause_verified": str(r.get("root_cause_verified", "0")).strip() in ("1", "true", "True"),
                        "corrective_action": str(r.get("corrective_action", "") or "").strip(),
                        "action_effectiveness": eff,
                        "closed_date": closed_dt.isoformat() if closed_dt else None,
                    }
                )
    else:
        raise ValueError("dataset_type must be 'batches' or 'complaints'")

    job = ImportJob(
        workspace_id=workspace_id,
        filename=sanitize_filename(filename),
        status="preview",
        counts_json={
            "dataset_type": dataset_type,
            "total_rows": len(mapped_rows),
            "valid_rows": len(valid_rows),
            "error_rows": len(error_rows),
        },
        error_rows_json=error_rows[:500],
        payload_json={"dataset_type": dataset_type, "valid_rows": valid_rows},
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def commit_import(db: Session, job: ImportJob) -> ImportJob:
    """Transactionally commit valid rows from an ImportJob."""
    if job.status == "committed":
        return job
    if job.counts_json.get("error_rows", 0) > 0 and job.counts_json.get("valid_rows", 0) == 0:
        raise ValueError("No valid rows to commit.")

    payload = job.payload_json or {}
    dataset_type = payload.get("dataset_type")
    valid_rows = payload.get("valid_rows", [])

    # Cache/create products and customers
    products = {
        p.code: p for p in db.scalars(select(Product).where(Product.workspace_id == job.workspace_id)).all()
    }
    customers = {
        c.pseudonymous_code: c
        for c in db.scalars(select(Customer).where(Customer.workspace_id == job.workspace_id)).all()
    }

    def get_or_create_product(code: str) -> Product:
        if code not in products:
            p = Product(workspace_id=job.workspace_id, code=code, name=f"Product {code}")
            db.add(p)
            db.flush()
            products[code] = p
        return products[code]

    def get_or_create_customer(code: str) -> Customer:
        if code not in customers:
            c = Customer(workspace_id=job.workspace_id, pseudonymous_code=code)
            db.add(c)
            db.flush()
            customers[code] = c
        return customers[code]

    inserted = 0
    if dataset_type == "batches":
        for r in valid_rows:
            p = get_or_create_product(r["product_id"])
            c = get_or_create_customer(r["customer_id"])
            b = Batch(
                workspace_id=job.workspace_id,
                external_batch_id=r["batch_id"],
                product_id=p.id,
                customer_id=c.id,
                line_id=r["line_id"],
                supplier_id=r["supplier_id"],
                shift=r["shift"],
                dispatch_date=date.fromisoformat(r["dispatch_date"]) if r["dispatch_date"] else None,
                units_dispatched=r["units_dispatched"],
                temp_deviation_z=r["temp_deviation_z"],
                moisture_deviation_z=r["moisture_deviation_z"],
                weight_deviation_pct=r["weight_deviation_pct"],
                seal_defect_pct=r["seal_defect_pct"],
                storage_days=r["storage_days"],
                test_result=r["test_result"],
                observation_end=date.fromisoformat(r["observation_end"]) if r["observation_end"] else None,
                complaint_within_30d=r["complaint_within_30d"],
            )
            db.add(b)
            inserted += 1
    elif dataset_type == "complaints":
        batches_by_ext = {
            b.external_batch_id: b
            for b in db.scalars(select(Batch).where(Batch.workspace_id == job.workspace_id)).all()
        }
        for r in valid_rows:
            p = get_or_create_product(r["product_id"])
            c = get_or_create_customer(r["customer_id"])
            linked_b = batches_by_ext.get(r["batch_id"]) if r.get("batch_id") else None
            comp = Complaint(
                workspace_id=job.workspace_id,
                external_complaint_id=r["complaint_id"],
                batch_id=linked_b.id if linked_b else None,
                complaint_date=date.fromisoformat(r["complaint_date"]),
                customer_id=c.id,
                product_id=p.id,
                category=r["category"],
                complaint_text=r["complaint_text"],
                severity=r["severity"],
                suspected_root_cause=r["suspected_root_cause"],
                root_cause_verified=r["root_cause_verified"],
                corrective_action=r["corrective_action"],
                action_effectiveness=r["action_effectiveness"],
                closed_date=date.fromisoformat(r["closed_date"]) if r["closed_date"] else None,
            )
            db.add(comp)
            inserted += 1

    job.status = "committed"
    job.counts_json = {**job.counts_json, "inserted_rows": inserted}
    db.add(
        AuditEvent(
            workspace_id=job.workspace_id,
            actor="qa_demo_user",
            event_type="IMPORT_COMMITTED",
            entity_id=str(job.id),
            details_json={"filename": job.filename, "dataset_type": dataset_type, "inserted": inserted},
        )
    )
    db.commit()
    db.refresh(job)
    return job


def generate_error_csv(job: ImportJob) -> str:
    """Return sanitized CSV text of rejected rows."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["row_number", "errors", "raw_json"])
    for err in job.error_rows_json or []:
        writer.writerow(
            [
                err.get("row_number", ""),
                neutralize_csv_cell(err.get("errors", "")),
                neutralize_csv_cell(json.dumps(err.get("raw", {}))),
            ]
        )
    return buf.getvalue()
