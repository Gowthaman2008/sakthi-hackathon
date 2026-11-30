"""Idempotent database seeder for ZeroDefect AI synthetic demonstration dataset."""
from __future__ import annotations

import csv
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import select  # noqa: E402
from app.config import settings  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.models import AuditEvent, Batch, Complaint, Customer, ModelRun, Product, Workspace  # noqa: E402


def seed() -> int:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        # 1. Workspaces (Synthetic Demo + Real Pilot separated)
        syn_ws = db.scalar(select(Workspace).where(Workspace.name == "Synthetic Demo (ABT-CPD Simulated)"))
        if not syn_ws:
            syn_ws = Workspace(name="Synthetic Demo (ABT-CPD Simulated)", data_origin="SYNTHETIC")
            db.add(syn_ws)
            db.flush()

        real_ws = db.scalar(select(Workspace).where(Workspace.name == "Real Pilot Workspace"))
        if not real_ws:
            real_ws = Workspace(name="Real Pilot Workspace", data_origin="REAL")
            db.add(real_ws)
            db.flush()

        # 2. Seed Batches idempotently
        batches_csv = settings.data_dir / "batches.csv"
        existing_batches = {
            b.external_batch_id: b
            for b in db.scalars(select(Batch).where(Batch.workspace_id == syn_ws.id)).all()
        }
        products = {
            p.code: p for p in db.scalars(select(Product).where(Product.workspace_id == syn_ws.id)).all()
        }
        customers = {
            c.pseudonymous_code: c
            for c in db.scalars(select(Customer).where(Customer.workspace_id == syn_ws.id)).all()
        }

        def get_product(code: str) -> Product:
            if code not in products:
                p = Product(workspace_id=syn_ws.id, code=code, name=f"Product {code}")
                db.add(p)
                db.flush()
                products[code] = p
            return products[code]

        def get_customer(code: str) -> Customer:
            if code not in customers:
                c = Customer(workspace_id=syn_ws.id, pseudonymous_code=code)
                db.add(c)
                db.flush()
                customers[code] = c
            return customers[code]

        added_batches = 0
        with batches_csv.open("r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                bid = row["batch_id"].strip()
                if bid in existing_batches:
                    continue
                p = get_product(row["product_id"].strip())
                c = get_customer(row["customer_id"].strip())
                b = Batch(
                    workspace_id=syn_ws.id,
                    external_batch_id=bid,
                    product_id=p.id,
                    customer_id=c.id,
                    line_id=row["line_id"].strip(),
                    supplier_id=row["supplier_id"].strip(),
                    shift=row["shift"].strip(),
                    dispatch_date=date.fromisoformat(row["dispatch_date"]) if row["dispatch_date"] else None,
                    units_dispatched=int(row["units_dispatched"]),
                    temp_deviation_z=float(row["temp_deviation_z"]),
                    moisture_deviation_z=float(row["moisture_deviation_z"]),
                    weight_deviation_pct=float(row["weight_deviation_pct"]),
                    seal_defect_pct=float(row["seal_defect_pct"]),
                    storage_days=int(row["storage_days"]),
                    test_result=row["test_result"].strip(),
                    observation_end=date.fromisoformat(row["observation_end"]) if row["observation_end"] else None,
                    complaint_within_30d=int(row["complaint_within_30d"]) if row["complaint_within_30d"] != "" else None,
                )
                db.add(b)
                existing_batches[bid] = b
                added_batches += 1

        db.flush()

        # 3. Seed Complaints idempotently
        complaints_csv = settings.data_dir / "complaints.csv"
        existing_complaints = set(
            db.scalars(select(Complaint.external_complaint_id).where(Complaint.workspace_id == syn_ws.id)).all()
        )
        added_complaints = 0
        with complaints_csv.open("r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                cid = row["complaint_id"].strip()
                if cid in existing_complaints:
                    continue
                ext_bid = row["batch_id"].strip()
                linked_b = existing_batches.get(ext_bid)
                p = get_product(row["product_id"].strip())
                c = get_customer(row["customer_id"].strip())
                comp = Complaint(
                    workspace_id=syn_ws.id,
                    external_complaint_id=cid,
                    batch_id=linked_b.id if linked_b else None,
                    complaint_date=date.fromisoformat(row["complaint_date"]),
                    customer_id=c.id,
                    product_id=p.id,
                    category=row["category"].strip(),
                    complaint_text=row["complaint_text"].strip(),
                    severity=row["severity"].strip(),
                    suspected_root_cause=row["suspected_root_cause"].strip(),
                    root_cause_verified=bool(int(row["root_cause_verified"])),
                    corrective_action=row["corrective_action"].strip(),
                    action_effectiveness=row["action_effectiveness"].strip(),
                    closed_date=date.fromisoformat(row["closed_date"]) if row["closed_date"] else None,
                )
                db.add(comp)
                existing_complaints.add(cid)
                added_complaints += 1

        if added_batches or added_complaints:
            db.add(
                AuditEvent(
                    workspace_id=syn_ws.id,
                    actor="seed_script",
                    event_type="DATABASE_SEEDED",
                    entity_id=str(syn_ws.id),
                    details_json={"added_batches": added_batches, "added_complaints": added_complaints},
                )
            )

        # 4. Ensure an active ModelRun is registered idempotently
        active_model = db.scalar(
            select(ModelRun).where(ModelRun.workspace_id == syn_ws.id, ModelRun.status == "active")
        )
        baseline_json = settings.data_dir / "baseline_results.json"
        if not active_model and (settings.models_dir / "risk_model.joblib").exists() and baseline_json.exists():
            rep = json.loads(baseline_json.read_text(encoding="utf-8"))
            db.add(
                ModelRun(
                    workspace_id=syn_ws.id,
                    algorithm="logistic_regression",
                    feature_schema_version="v1.0-predispatch-12",
                    data_hash="synthetic-seed-36",
                    train_window="obs_end < 2022-01-01",
                    validation_window="2022-01-01 <= dispatch < obs_end < 2024-01-01",
                    test_window="dispatch >= 2024-01-01",
                    metrics_json={**rep, "category_artifact_path": "models/category_model.joblib"},
                    threshold=float(rep.get("threshold_selected_on_validation", 0.17)),
                    artifact_path="models/risk_model.joblib",
                    status="active",
                )
            )
        db.commit()
        print(
            f"Seed complete. Workspace id={syn_ws.id}. "
            f"Added batches={added_batches}, total batches={len(existing_batches)}. "
            f"Added complaints={added_complaints}, total complaints={len(existing_complaints)}."
        )
        return syn_ws.id
    finally:
        db.close()


if __name__ == "__main__":
    seed()
