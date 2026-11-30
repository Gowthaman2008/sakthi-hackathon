"""Pre-dispatch risk prediction, what-if compare, demo scenarios, and automatic idempotent alert creation."""
import json
from pathlib import Path
import joblib
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..ml.pipeline import score_single_record
from ..ml.recommendations import generate_recommendations
from ..models import Alert, AuditEvent, ModelRun, Prediction, Workspace
from ..schemas import PredictionCompareRequest, PredictionRequest

router = APIRouter(tags=["predictions"])
_MODEL_CACHE: dict[str, object] = {}


def _resolve_model_path(recorded_path: str | None, fallback_filename: str) -> Path | None:
    """Resolve model path cross-platform (Windows local vs Linux Vercel /var/task/models)."""
    if recorded_path:
        p = Path(recorded_path)
        if p.exists():
            return p
        local_rel = settings.models_dir / p.name
        if local_rel.exists():
            return local_rel
    fallback = settings.models_dir / fallback_filename
    return fallback if fallback.exists() else None


def _load_cached_joblib(path: Path):
    key = str(path.resolve())
    if key not in _MODEL_CACHE:
        _MODEL_CACHE[key] = joblib.load(path)
    return _MODEL_CACHE[key]


def _load_active_models(db: Session, workspace_id: int):
    ws = db.get(Workspace, workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found.")

    run = db.scalar(
        select(ModelRun)
        .where(ModelRun.workspace_id == workspace_id, ModelRun.status == "active")
        .order_by(ModelRun.id.desc())
    )
    if not run:
        raise HTTPException(
            status_code=503,
            detail="No active risk model for this workspace. Train or activate a model in Model Lab first.",
        )

    risk_path = _resolve_model_path(run.artifact_path, "risk_model.joblib")
    if not risk_path:
        raise HTTPException(status_code=503, detail=f"Model artifact missing for run {run.id}.")

    # Load only trusted artifact paths recorded in ModelRun (cached lazily per container)
    risk_model = _load_cached_joblib(risk_path)

    cat_path_str = (run.metrics_json or {}).get("category_artifact_path")
    cat_path = _resolve_model_path(cat_path_str, "category_model.joblib")
    cat_model = _load_cached_joblib(cat_path) if cat_path else None

    return ws, run, risk_model, cat_model


@router.get("/api/demo-scenarios")
def get_demo_scenarios():
    path = settings.data_dir / "demo_scenarios.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="demo_scenarios.json not found.")
    return json.loads(path.read_text(encoding="utf-8"))


@router.post("/api/predictions")
def create_prediction(payload: PredictionRequest, db: Session = Depends(get_db)):
    ws, run, risk_model, cat_model = _load_active_models(db, payload.workspace_id)
    features_dict = payload.features.model_dump()
    result = score_single_record(risk_model, cat_model, features_dict, run.threshold)
    recs = generate_recommendations(features_dict, result)

    pred = Prediction(
        workspace_id=ws.id,
        batch_id=payload.batch_id,
        model_run_id=run.id,
        feature_snapshot_json=features_dict,
        probability=result["probability"],
        conditional_categories_json=result["conditional_categories"],
        contributions_json=result["contributions"],
        risk_band=result["risk_band"],
        data_origin=ws.data_origin,
    )
    db.add(pred)
    db.flush()

    alert_obj = None
    if result["above_threshold"] and payload.create_alert_if_elevated:
        existing_alert = db.scalar(
            select(Alert).where(
                Alert.workspace_id == ws.id,
                Alert.prediction_id == pred.id,
                Alert.type == "PRE_DISPATCH_ELEVATED_RISK",
            )
        )
        if not existing_alert:
            top_cat = (
                result["conditional_categories"][0]["category"]
                if result["conditional_categories"]
                else "Quality deviation"
            )
            alert_obj = Alert(
                workspace_id=ws.id,
                prediction_id=pred.id,
                type="PRE_DISPATCH_ELEVATED_RISK",
                severity="High",
                title=f"Elevated 30d Complaint Risk ({result['probability']*100:.1f}%) — {features_dict['product_id']} / {features_dict['line_id']}",
                message=(
                    f"Pre-dispatch score {result['probability']*100:.2f}% exceeds stored threshold "
                    f"({run.threshold*100:.1f}%). Top conditional category: {top_cat}. QA review suggested."
                ),
                state="open",
            )
            db.add(alert_obj)
            db.flush()
            db.add(
                AuditEvent(
                    workspace_id=ws.id,
                    actor="system",
                    event_type="ALERT_CREATED",
                    entity_id=str(alert_obj.id),
                    details_json={"prediction_id": pred.id, "probability": result["probability"]},
                )
            )

    db.commit()
    db.refresh(pred)

    return {
        "id": pred.id,
        "workspace_id": ws.id,
        "data_origin": ws.data_origin,
        "model_run_id": run.id,
        "model_version": f"run-{run.id} ({run.algorithm})",
        "scored_at": pred.scored_at.isoformat(),
        "alert_id": alert_obj.id if alert_obj else None,
        "recommendations": recs,
        "disclaimer": (
            "Simulated/statistical pre-dispatch risk estimate, not a causal proof or automatic release decision."
        ),
        **result,
    }


@router.post("/api/predictions/compare")
def compare_predictions(payload: PredictionCompareRequest, db: Session = Depends(get_db)):
    ws, run, risk_model, cat_model = _load_active_models(db, payload.workspace_id)
    base_dict = payload.baseline.model_dump()
    scen_dict = payload.scenario.model_dump()

    base_res = score_single_record(risk_model, cat_model, base_dict, run.threshold)
    scen_res = score_single_record(risk_model, cat_model, scen_dict, run.threshold)

    return {
        "data_origin": ws.data_origin,
        "model_run_id": run.id,
        "threshold": run.threshold,
        "baseline": {**base_res, "recommendations": generate_recommendations(base_dict, base_res)},
        "scenario": {**scen_res, "recommendations": generate_recommendations(scen_dict, scen_res)},
        "delta_probability": round(scen_res["probability"] - base_res["probability"], 6),
        "disclaimer": "What-if comparison changes pre-dispatch inputs only; simulated score change is not causal proof.",
    }


@router.get("/api/predictions/{prediction_id}")
def get_prediction(prediction_id: int, db: Session = Depends(get_db)):
    pred = db.get(Prediction, prediction_id)
    if not pred:
        raise HTTPException(status_code=404, detail="Prediction not found.")
    return {
        "id": pred.id,
        "workspace_id": pred.workspace_id,
        "model_run_id": pred.model_run_id,
        "scored_at": pred.scored_at.isoformat(),
        "features": pred.feature_snapshot_json,
        "probability": pred.probability,
        "conditional_categories": pred.conditional_categories_json,
        "contributions": pred.contributions_json,
        "risk_band": pred.risk_band,
        "data_origin": pred.data_origin,
    }
