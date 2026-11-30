"""Train and register pre-dispatch risk, conditional category, and text classifier models."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

import pandas as pd  # noqa: E402
from sqlalchemy import select  # noqa: E402
from app.config import settings  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.ml.pipeline import train_and_evaluate  # noqa: E402
from app.ml.text_classifier import train_text_classifier  # noqa: E402
from app.models import AuditEvent, ModelRun, Workspace  # noqa: E402


def main():
    db = SessionLocal()
    try:
        ws = db.scalar(select(Workspace).where(Workspace.data_origin == "SYNTHETIC"))
        if not ws:
            raise RuntimeError("Synthetic workspace not found. Run scripts/seed_db.py first.")

        batches_df = pd.read_csv(settings.data_dir / "batches.csv")
        complaints_df = pd.read_csv(settings.data_dir / "complaints.csv")

        result = train_and_evaluate(
            batches_df=batches_df,
            complaints_df=complaints_df,
            models_dir=settings.models_dir,
            workspace_id=ws.id,
            train_end="2022-01-01",
            val_end="2024-01-01",
        )

        # Deactivate prior active runs for this workspace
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
            status="active",
        )
        db.add(run)
        db.flush()

        # Train TF-IDF text classifier
        txt_path = settings.models_dir / f"text_classifier_ws{ws.id}.joblib"
        _, txt_info = train_text_classifier(complaints_df, save_path=txt_path)

        db.add(
            AuditEvent(
                workspace_id=ws.id,
                actor="train_script",
                event_type="MODEL_TRAINED",
                entity_id=str(run.id),
                details_json={"threshold": run.threshold, "text_classifier": txt_info},
            )
        )
        db.commit()
        print(json.dumps({"model_run_id": run.id, "threshold": run.threshold, "metrics": result["metrics_json"]}, indent=2))
    finally:
        db.close()


if __name__ == "__main__":
    main()
