"""Tests for dashboard denominators, Pareto descending + 100% cumulative, and workspace isolation."""
from datetime import date
from app.models import Batch, Complaint, Customer, Product, Workspace


def test_dashboard_denominators_and_pareto(client, test_db):
    ws1 = Workspace(name="Syn Test", data_origin="SYNTHETIC")
    ws2 = Workspace(name="Real Test", data_origin="REAL")
    test_db.add_all([ws1, ws2])
    test_db.flush()

    p1 = Product(workspace_id=ws1.id, code="P01", name="Product P01")
    c1 = Customer(workspace_id=ws1.id, pseudonymous_code="C001")
    test_db.add_all([p1, c1])
    test_db.flush()

    # 2 matured batches (1 positive, 1 negative) + 1 immature/draft batch (None)
    b1 = Batch(
        workspace_id=ws1.id, external_batch_id="B1", product_id=p1.id, customer_id=c1.id,
        line_id="L01", supplier_id="S01", shift="A", dispatch_date=date(2024, 1, 10),
        units_dispatched=100, temp_deviation_z=0.1, moisture_deviation_z=0.1,
        weight_deviation_pct=0.2, seal_defect_pct=0.1, storage_days=2, test_result="PASS",
        observation_end=date(2024, 2, 9), complaint_within_30d=1,
    )
    b2 = Batch(
        workspace_id=ws1.id, external_batch_id="B2", product_id=p1.id, customer_id=c1.id,
        line_id="L01", supplier_id="S01", shift="A", dispatch_date=date(2024, 1, 15),
        units_dispatched=100, temp_deviation_z=0.1, moisture_deviation_z=0.1,
        weight_deviation_pct=0.2, seal_defect_pct=0.1, storage_days=2, test_result="PASS",
        observation_end=date(2024, 2, 14), complaint_within_30d=0,
    )
    b3 = Batch(
        workspace_id=ws1.id, external_batch_id="B3", product_id=p1.id, customer_id=c1.id,
        line_id="L01", supplier_id="S01", shift="A", dispatch_date=date(2026, 11, 20),
        units_dispatched=100, temp_deviation_z=0.1, moisture_deviation_z=0.1,
        weight_deviation_pct=0.2, seal_defect_pct=0.1, storage_days=2, test_result="PASS",
        observation_end=date(2026, 12, 20), complaint_within_30d=None,
    )
    test_db.add_all([b1, b2, b3])
    test_db.flush()

    comp1 = Complaint(
        workspace_id=ws1.id, external_complaint_id="CMP1", batch_id=b1.id,
        complaint_date=date(2024, 1, 20), customer_id=c1.id, product_id=p1.id,
        category="Packaging", complaint_text="Seal defect", severity="High",
        suspected_root_cause="Sealing variation", root_cause_verified=False,
        corrective_action="Inspect seals", action_effectiveness="Ineffective",
    )
    comp2 = Complaint(
        workspace_id=ws1.id, external_complaint_id="CMP2", batch_id=None,
        complaint_date=date(2024, 1, 22), customer_id=c1.id, product_id=p1.id,
        category="Quality deviation", complaint_text="Spec mismatch", severity="Low",
        suspected_root_cause="Process variability", root_cause_verified=True,
        corrective_action="Check limits", action_effectiveness="Effective",
    )
    test_db.add_all([comp1, comp2])
    test_db.commit()

    # Check dashboard metrics
    res = client.get(f"/api/dashboard?workspace_id={ws1.id}")
    assert res.status_code == 200
    kpis = res.json()["kpis"]
    assert kpis["total_batches"] == 3
    assert kpis["matured_batches"] == 2
    assert kpis["positive_matured_batches"] == 1
    assert kpis["complaints_per_1000_matured"] == 500.0
    assert kpis["total_complaints"] == 2
    assert kpis["ineffective_action_share"] == 0.5

    # Check empty workspace isolation (zero denominator -> null rate)
    res2 = client.get(f"/api/dashboard?workspace_id={ws2.id}")
    assert res2.status_code == 200
    assert res2.json()["kpis"]["matured_batches"] == 0
    assert res2.json()["kpis"]["complaints_per_1000_matured"] is None

    # Check Pareto
    pareto = client.get(f"/api/analytics/pareto?workspace_id={ws1.id}&group_by=category").json()
    assert pareto["total_complaints"] == 2
    assert pareto["items"][-1]["cumulative_pct"] == 100.0
