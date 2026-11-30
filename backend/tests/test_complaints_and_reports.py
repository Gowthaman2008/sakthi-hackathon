"""Tests for complaints CRUD, CSV formula neutralization, and unlabeled draft batches."""
from app.models import Workspace


def test_complaints_and_export_neutralization(client, test_db):
    ws = Workspace(name="Export Test WS", data_origin="SYNTHETIC")
    test_db.add(ws)
    test_db.commit()

    # Create complaint with formula-like text
    res = client.post(
        "/api/complaints",
        json={
            "workspace_id": ws.id,
            "complaint_date": "2025-05-01",
            "customer_code": "C001",
            "product_code": "P01",
            "category": "Packaging",
            "complaint_text": "=CMD|' /C calc'!A0",
            "severity": "High",
        },
    )
    assert res.status_code == 201

    # Export CSV and verify formula prefix is neutralized
    exp = client.get(f"/api/reports/export?workspace_id={ws.id}&format=csv")
    assert exp.status_code == 200
    assert "'=CMD" in exp.text
    assert "SYNTHETIC DEMO DATA" in exp.text

    # New batch without observation stays unlabeled (None)
    b_res = client.post(
        "/api/batches",
        json={
            "workspace_id": ws.id,
            "external_batch_id": "NEW-DRAFT-1",
            "product_code": "P01",
            "customer_code": "C001",
            "line_id": "L01",
            "supplier_id": "S01",
            "shift": "A",
            "units_dispatched": 100,
            "temp_deviation_z": 0.0,
            "moisture_deviation_z": 0.0,
            "weight_deviation_pct": 0.1,
            "seal_defect_pct": 0.1,
            "storage_days": 1,
            "test_result": "PASS",
        },
    )
    assert b_res.status_code == 201
    assert b_res.json()["complaint_within_30d"] is None
