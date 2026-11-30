"""End-to-end API smoke verification script against a running or TestClient backend."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402


def main():
    client = TestClient(app)

    r = client.get("/api/readiness")
    assert r.status_code == 200, r.text
    print("Readiness:", r.json())

    workspaces = client.get("/api/workspaces").json()
    syn_ws = next(w for w in workspaces if w["data_origin"] == "SYNTHETIC")
    ws_id = syn_ws["id"]

    dash = client.get(f"/api/dashboard?workspace_id={ws_id}").json()
    print("Dashboard KPIs:", dash["kpis"])
    assert dash["kpis"]["matured_batches"] == 9500
    assert dash["kpis"]["total_complaints"] == 1877

    pareto = client.get(f"/api/analytics/pareto?workspace_id={ws_id}&group_by=category").json()
    assert pareto["items"][-1]["cumulative_pct"] == 100.0

    scenarios = client.get("/api/demo-scenarios").json()
    base_pred = client.post(
        "/api/predictions",
        json={"workspace_id": ws_id, "features": scenarios["baseline"], "create_alert_if_elevated": True},
    ).json()
    elev_pred = client.post(
        "/api/predictions",
        json={"workspace_id": ws_id, "features": scenarios["elevated_risk"], "create_alert_if_elevated": True},
    ).json()
    print(f"Baseline risk: {base_pred['probability']*100:.2f}% (alert={base_pred['above_threshold']})")
    print(f"Elevated risk: {elev_pred['probability']*100:.2f}% (alert={elev_pred['above_threshold']})")
    assert elev_pred["probability"] > base_pred["probability"]
    assert elev_pred["alert_id"] is not None

    print("Smoke verification PASSED.")


if __name__ == "__main__":
    main()
