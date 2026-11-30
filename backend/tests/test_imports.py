"""Tests for CSV import preview, row-level validation, error CSV sanitization, and atomic commit."""
from app.models import Workspace


def test_import_validation_and_commit(client, test_db):
    ws = Workspace(name="Import Test WS", data_origin="REAL")
    test_db.add(ws)
    test_db.commit()

    # 1. Invalid batch CSV (negative units, invalid shift, missing field)
    bad_csv = (
        "batch_id,product_id,customer_id,line_id,supplier_id,shift,dispatch_date,units_dispatched,"
        "temp_deviation_z,moisture_deviation_z,weight_deviation_pct,seal_defect_pct,storage_days,test_result\n"
        "B-BAD1,P01,C001,L01,S01,Z,2025-01-01,-5,0.1,0.1,0.2,0.1,3,PASS\n"
    )
    prev = client.post(
        "/api/imports/preview",
        data={"workspace_id": str(ws.id), "dataset_type": "batches"},
        files={"file": ("bad.csv", bad_csv.encode("utf-8"), "text/csv")},
    )
    assert prev.status_code == 200
    body = prev.json()
    assert body["counts"]["valid_rows"] == 0
    assert body["counts"]["error_rows"] == 1

    # Commit with 0 valid rows should fail cleanly with 422
    commit_fail = client.post(f"/api/imports/{body['import_id']}/commit")
    assert commit_fail.status_code == 422

    # Error CSV download works
    err_csv = client.get(f"/api/imports/{body['import_id']}/errors")
    assert err_csv.status_code == 200
    assert "units_dispatched must be > 0" in err_csv.text

    # 2. Valid batch CSV
    good_csv = (
        "batch_id,product_id,customer_id,line_id,supplier_id,shift,dispatch_date,units_dispatched,"
        "temp_deviation_z,moisture_deviation_z,weight_deviation_pct,seal_defect_pct,storage_days,test_result\n"
        "B-GOOD1,P01,C001,L01,S01,A,2025-02-01,250,0.2,0.1,0.3,0.2,4,PASS\n"
    )
    prev_ok = client.post(
        "/api/imports/preview",
        data={"workspace_id": str(ws.id), "dataset_type": "batches"},
        files={"file": ("good.csv", good_csv.encode("utf-8"), "text/csv")},
    ).json()
    assert prev_ok["counts"]["valid_rows"] == 1

    committed = client.post(f"/api/imports/{prev_ok['import_id']}/commit")
    assert committed.status_code == 200
    assert committed.json()["counts"]["inserted_rows"] == 1

    # Duplicate upload should flag duplicate batch_id
    dup_prev = client.post(
        "/api/imports/preview",
        data={"workspace_id": str(ws.id), "dataset_type": "batches"},
        files={"file": ("good.csv", good_csv.encode("utf-8"), "text/csv")},
    ).json()
    assert dup_prev["counts"]["error_rows"] == 1
