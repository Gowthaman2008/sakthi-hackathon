"""Tests for predictions, scenario compare, alert idempotency, and CAPA action lifecycle."""
import json
from pathlib import Path
import pandas as pd

from app.config import settings
from app.ml.pipeline import train_and_evaluate
from app.models import ModelRun, Workspace


def test_prediction_alert_and_action_lifecycle(client, test_db, tmp_path):
    ws = Workspace(name="Pred Test WS", data_origin="SYNTHETIC")
    test_db.add(ws)
    test_db.flush()

    batches_df = pd.read_csv(settings.data_dir / "batches.csv")
    complaints_df = pd.read_csv(settings.data_dir / "complaints.csv")
    trained = train_and_evaluate(batches_df, complaints_df, tmp_path, ws.id)

    run = ModelRun(
        workspace_id=ws.id,
        algorithm=trained["algorithm"],
        feature_schema_version=trained["feature_schema_version"],
        data_hash=trained["data_hash"],
        train_window=trained["train_window"],
        validation_window=trained["validation_window"],
        test_window=trained["test_window"],
        metrics_json={**trained["metrics_json"], "category_artifact_path": trained["category_artifact_path"]},
        threshold=trained["threshold"],
        artifact_path=trained["artifact_path"],
        status="active",
    )
    test_db.add(run)
    test_db.commit()

    scenarios = json.loads((settings.data_dir / "demo_scenarios.json").read_text(encoding="utf-8"))

    # Baseline -> no alert
    base_res = client.post(
        "/api/predictions",
        json={"workspace_id": ws.id, "features": scenarios["baseline"], "create_alert_if_elevated": True},
    )
    assert base_res.status_code == 200
    base_data = base_res.json()
    assert base_data["above_threshold"] is False
    assert base_data["alert_id"] is None

    # Elevated -> creates alert
    elev_res = client.post(
        "/api/predictions",
        json={"workspace_id": ws.id, "features": scenarios["elevated_risk"], "create_alert_if_elevated": True},
    )
    assert elev_res.status_code == 200
    elev_data = elev_res.json()
    assert elev_data["above_threshold"] is True
    assert elev_data["probability"] > base_data["probability"]
    alert_id = elev_data["alert_id"]
    assert alert_id is not None

    # Compare endpoint
    cmp_res = client.post(
        "/api/predictions/compare",
        json={"workspace_id": ws.id, "baseline": scenarios["baseline"], "scenario": scenarios["elevated_risk"]},
    )
    assert cmp_res.status_code == 200
    assert cmp_res.json()["delta_probability"] > 0

    # Acknowledge alert
    ack = client.patch(f"/api/alerts/{alert_id}", json={"state": "acknowledged", "acknowledged_by": "qa_lead"})
    assert ack.status_code == 200
    assert ack.json()["state"] == "acknowledged"

    # Create action -> approve -> complete -> review effectiveness
    act = client.post(
        "/api/actions",
        json={
            "workspace_id": ws.id,
            "alert_id": alert_id,
            "owner": "QA Engineer 1",
            "due_date": "2026-12-15",
            "type": "Seal Integrity Inspection",
            "recommendation": "Inspect seal integrity and verify sealing temperature.",
        },
    )
    assert act.status_code == 201
    action_id = act.json()["id"]

    # Reject without reason must fail 422
    bad_reject = client.patch(f"/api/actions/{action_id}", json={"status": "rejected"})
    assert bad_reject.status_code == 422

    assert client.patch(f"/api/actions/{action_id}", json={"status": "qa_approved"}).status_code == 200
    assert client.patch(f"/api/actions/{action_id}", json={"status": "completed"}).status_code == 200
    eff = client.post(
        f"/api/actions/{action_id}/review-effectiveness",
        json={"effectiveness": "Effective", "notes": "Sealing settings verified."},
    )
    assert eff.status_code == 200
    assert eff.json()["status"] == "effectiveness_reviewed"

    # Audit events recorded
    audit = client.get(f"/api/audit?workspace_id={ws.id}").json()["items"]
    event_types = {e["event_type"] for e in audit}
    assert {"ALERT_CREATED", "ALERT_UPDATED", "ACTION_CREATED", "ACTION_UPDATED", "ACTION_EFFECTIVENESS_REVIEWED"}.issubset(
        event_types
    )


def test_low_medium_high_risk_and_dispatch_gate(client, test_db, tmp_path):
    ws = Workspace(name="Dispatch Gate WS", data_origin="SYNTHETIC")
    test_db.add(ws)
    test_db.flush()

    batches_df = pd.read_csv(settings.data_dir / "batches.csv")
    complaints_df = pd.read_csv(settings.data_dir / "complaints.csv")
    trained = train_and_evaluate(batches_df, complaints_df, tmp_path, ws.id)

    run = ModelRun(
        workspace_id=ws.id,
        algorithm=trained["algorithm"],
        feature_schema_version=trained["feature_schema_version"],
        data_hash=trained["data_hash"],
        train_window=trained["train_window"],
        validation_window=trained["validation_window"],
        test_window=trained["test_window"],
        metrics_json={**trained["metrics_json"], "category_artifact_path": trained["category_artifact_path"]},
        threshold=trained["threshold"],
        artifact_path=trained["artifact_path"],
        status="active",
    )
    test_db.add(run)
    test_db.commit()

    # Create draft batch before dispatch
    batch_res = client.post(
        "/api/batches",
        json={
            "workspace_id": ws.id,
            "external_batch_id": "PRE-DISP-001",
            "product_code": "P04",
            "customer_code": "C003",
            "line_id": "L03",
            "supplier_id": "S02",
            "shift": "C",
            "units_dispatched": 1200,
            "temp_deviation_z": 2.2,
            "moisture_deviation_z": 1.9,
            "weight_deviation_pct": 2.6,
            "seal_defect_pct": 3.8,
            "storage_days": 18,
            "test_result": "REVIEW",
        },
    )
    assert batch_res.status_code == 201
    batch_id = batch_res.json()["id"]

    # Low, medium, high risk scoring
    low_feat = {
        "product_id": "P01", "customer_id": "C001", "line_id": "L01", "supplier_id": "S01",
        "shift": "A", "units_dispatched": 500, "temp_deviation_z": 0.1, "moisture_deviation_z": 0.1,
        "weight_deviation_pct": 0.2, "seal_defect_pct": 0.1, "storage_days": 2, "test_result": "PASS",
    }
    med_feat = {
        "product_id": "P04", "customer_id": "C003", "line_id": "L03", "supplier_id": "S02",
        "shift": "C", "units_dispatched": 1200, "temp_deviation_z": 1.1, "moisture_deviation_z": 0.9,
        "weight_deviation_pct": 1.2, "seal_defect_pct": 1.5, "storage_days": 10, "test_result": "PASS",
    }
    high_feat = {
        "product_id": "P04", "customer_id": "C003", "line_id": "L03", "supplier_id": "S02",
        "shift": "C", "units_dispatched": 1200, "temp_deviation_z": 2.2, "moisture_deviation_z": 1.9,
        "weight_deviation_pct": 2.6, "seal_defect_pct": 3.8, "storage_days": 18, "test_result": "REVIEW",
    }

    p_low = client.post("/api/predictions", json={"workspace_id": ws.id, "features": low_feat}).json()
    p_med = client.post("/api/predictions", json={"workspace_id": ws.id, "features": med_feat}).json()
    p_high = client.post(
        "/api/predictions",
        json={"workspace_id": ws.id, "batch_id": batch_id, "features": high_feat, "create_alert_if_elevated": True},
    ).json()

    assert p_low["probability"] < p_med["probability"] < p_high["probability"]
    assert p_high["above_threshold"] is True
    alert_id = p_high["alert_id"]
    assert alert_id is not None

    # Unresolved high-risk batch CANNOT be approved (PASS) -> 409 Conflict
    blocked = client.patch(f"/api/batches/{batch_id}", json={"test_result": "PASS"})
    assert blocked.status_code == 409

    # Create action & verify skipping QA approval is blocked (422)
    act = client.post(
        "/api/actions",
        json={
            "workspace_id": ws.id, "alert_id": alert_id, "owner": "QA Manager",
            "type": "Seal Integrity Inspection", "recommendation": "Inspect seals before dispatch.",
        },
    ).json()
    skip_qa = client.patch(f"/api/actions/{act['id']}", json={"status": "completed"})
    assert skip_qa.status_code == 422

    # Authorized QA workflow: approve action -> complete -> acknowledge/resolve alert -> reassess batch -> PASS
    assert client.patch(f"/api/actions/{act['id']}", json={"status": "qa_approved"}).status_code == 200
    assert client.patch(f"/api/actions/{act['id']}", json={"status": "completed"}).status_code == 200
    assert client.patch(f"/api/alerts/{alert_id}", json={"state": "resolved", "acknowledged_by": "qa_manager"}).status_code == 200

    reassess = client.patch(
        f"/api/batches/{batch_id}",
        json={"seal_defect_pct": 0.3, "test_result": "PASS", "qa_reviewer": "qa_manager"},
    )
    assert reassess.status_code == 200
    assert reassess.json()["test_result"] == "PASS"
