"""Model Lab endpoints: list runs, train chronological baseline, view metrics, activate/rollback."""
import threading
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..ml.pipeline import train_and_evaluate
from ..models import AuditEvent, Batch, Complaint, ModelRun, Product, Workspace
from ..schemas import TrainModelRequest

router = APIRouter(prefix="/api/models", tags=["models"])
_TRAIN_LOCK = threading.Lock()


@router.get("")
def list_models(workspace_id: int = Query(...), db: Session = Depends(get_db)):
    ws = db.get(Workspace, workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found.")
    runs = list(
        db.scalars(select(ModelRun).where(ModelRun.workspace_id == workspace_id).order_by(ModelRun.id.desc())).all()
    )
    return {
        "data_origin": ws.data_origin,
        "models": [
            {
                "id": r.id,
                "algorithm": r.algorithm,
                "trained_at": r.trained_at.isoformat(),
                "feature_schema_version": r.feature_schema_version,
                "data_hash": r.data_hash,
                "train_window": r.train_window,
                "validation_window": r.validation_window,
                "test_window": r.test_window,
                "threshold": r.threshold,
                "status": r.status,
                "metrics": r.metrics_json,
            }
            for r in runs
        ],
    }


@router.post("/train")
def train_model(payload: TrainModelRequest, db: Session = Depends(get_db)):
    if settings.is_vercel:
        raise HTTPException(
            status_code=501,
            detail=(
                "Runtime model retraining is disabled in serverless production to preserve immutable artifacts. "
                "Train offline with 'python scripts/train_models.py' and redeploy via GitHub."
            ),
        )
    ws = db.get(Workspace, payload.workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found.")

    if not _TRAIN_LOCK.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="A model training job is already in progress.")

    try:
        b_rows = db.execute(
            select(
                Batch.external_batch_id,
                Batch.dispatch_date,
                Batch.observation_end,
                Batch.complaint_within_30d,
                Product.code.label("product_id"),
                Batch.line_id,
                Batch.supplier_id,
                Batch.shift,
                Batch.units_dispatched,
                Batch.temp_deviation_z,
                Batch.moisture_deviation_z,
                Batch.weight_deviation_pct,
                Batch.seal_defect_pct,
                Batch.storage_days,
                Batch.test_result,
                Batch.customer_id,
            )
            .join(Product, Batch.product_id == Product.id)
            .where(Batch.workspace_id == ws.id, Batch.complaint_within_30d.is_not(None))
        ).all()

        if not b_rows:
            raise HTTPException(status_code=422, detail="Data readiness error: no matured batches with labels found.")

        # Map customer_id to pseudonymous_code
        from ..models import Customer

        cust_map = {
            c.id: c.pseudonymous_code
            for c in db.scalars(select(Customer).where(Customer.workspace_id == ws.id)).all()
        }

        b_dicts = []
        for r in b_rows:
            b_dicts.append(
                {
                    "batch_id": r.external_batch_id,
                    "dispatch_date": r.dispatch_date.isoformat() if r.dispatch_date else None,
                    "observation_end": r.observation_end.isoformat() if r.observation_end else None,
                    "complaint_within_30d": r.complaint_within_30d,
                    "product_id": r.product_id,
                    "customer_id": cust_map.get(r.customer_id, "UNKNOWN"),
                    "line_id": r.line_id,
                    "supplier_id": r.supplier_id,
                    "shift": r.shift,
                    "units_dispatched": r.units_dispatched,
                    "temp_deviation_z": r.temp_deviation_z,
                    "moisture_deviation_z": r.moisture_deviation_z,
                    "weight_deviation_pct": r.weight_deviation_pct,
                    "seal_defect_pct": r.seal_defect_pct,
                    "storage_days": r.storage_days,
                    "test_result": r.test_result,
                }
            )
        batches_df = pd.DataFrame(b_dicts)

        c_rows = db.execute(
            select(Batch.external_batch_id.label("batch_id"), Complaint.category)
            .join(Batch, Complaint.batch_id == Batch.id)
            .where(Complaint.workspace_id == ws.id)
        ).all()
        complaints_df = pd.DataFrame(c_rows, columns=["batch_id", "category"]) if c_rows else pd.DataFrame()

        try:
            result = train_and_evaluate(
                batches_df=batches_df,
                complaints_df=complaints_df,
                models_dir=settings.models_dir,
                workspace_id=ws.id,
                train_end=payload.train_end,
                val_end=payload.val_end,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))

        if payload.activate:
            for prev in db.scalars(
                select(ModelRun).where(ModelRun.workspace_id == ws.id, ModelRun.status == "active")
            ).all():
                prev.status = "archived"

        metrics_payload = {
            **result["metrics_json"],
            "category_artifact_path": result["category_artifact_path"],
        }

        run = ModelRun(
            workspace_id=ws.id,
            algorithm=result["algorithm"],
            feature_schema_version=result["feature_schema_version"],
            data_hash=result["data_hash"],
            train_window=result["train_window"],
            validation_window=result["validation_window"],
            test_window=result["test_window"],
            metrics_json=metrics_payload,
            threshold=result["threshold"],
            artifact_path=result["artifact_path"],
            status="active" if payload.activate else "archived",
        )
        db.add(run)
        db.flush()
        db.add(
            AuditEvent(
                workspace_id=ws.id,
                actor="qa_demo_user",
                event_type="MODEL_TRAINED",
                entity_id=str(run.id),
                details_json={"threshold": run.threshold, "test": result["metrics_json"]["test"]},
            )
        )
        db.commit()
        db.refresh(run)
        return {
            "id": run.id,
            "status": run.status,
            "threshold": run.threshold,
            "metrics": run.metrics_json,
        }
    finally:
        _TRAIN_LOCK.release()


@router.get("/{model_id}/metrics")
def get_model_metrics(model_id: int, db: Session = Depends(get_db)):
    run = db.get(ModelRun, model_id)
    if not run:
        raise HTTPException(status_code=404, detail="Model run not found.")
    return {
        "id": run.id,
        "algorithm": run.algorithm,
        "trained_at": run.trained_at.isoformat(),
        "threshold": run.threshold,
        "status": run.status,
        "metrics": run.metrics_json,
    }


@router.post("/{model_id}/activate")
def activate_model(model_id: int, db: Session = Depends(get_db)):
    run = db.get(ModelRun, model_id)
    if not run:
        raise HTTPException(status_code=404, detail="Model run not found.")

    for prev in db.scalars(
        select(ModelRun).where(ModelRun.workspace_id == run.workspace_id, ModelRun.status == "active")
    ).all():
        prev.status = "archived"

    run.status = "active"
    db.add(
        AuditEvent(
            workspace_id=run.workspace_id,
            actor="qa_demo_user",
            event_type="MODEL_ACTIVATED",
            entity_id=str(run.id),
            details_json={"algorithm": run.algorithm},
        )
    )
    db.commit()
    return {"id": run.id, "status": run.status}
