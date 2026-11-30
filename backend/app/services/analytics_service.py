"""Database-backed analytics, Pareto, trends, recurrence, and root-cause evidence."""
from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Any
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Action, Alert, Batch, Complaint, Customer, Product


def _apply_batch_filters(stmt, workspace_id: int, date_from: date | None, date_to: date | None, product: str | None, line: str | None):
    stmt = stmt.where(Batch.workspace_id == workspace_id)
    if date_from:
        stmt = stmt.where(Batch.dispatch_date >= date_from)
    if date_to:
        stmt = stmt.where(Batch.dispatch_date <= date_to)
    if product:
        stmt = stmt.join(Product, Batch.product_id == Product.id).where(Product.code == product)
    if line:
        stmt = stmt.where(Batch.line_id == line)
    return stmt


def get_dashboard_summary(
    db: Session,
    workspace_id: int,
    date_from: date | None = None,
    date_to: date | None = None,
    product: str | None = None,
    line: str | None = None,
) -> dict[str, Any]:
    """Compute overview KPIs, product-line heatmap, and data completeness using real DB queries."""
    # Matured batches (observation complete / complaint_within_30d is not null)
    b_stmt = select(
        Batch.id,
        Batch.dispatch_date,
        Batch.line_id,
        Batch.complaint_within_30d,
        Product.code.label("product_code"),
    ).join(Product, Batch.product_id == Product.id).where(Batch.workspace_id == workspace_id)

    if date_from:
        b_stmt = b_stmt.where(Batch.dispatch_date >= date_from)
    if date_to:
        b_stmt = b_stmt.where(Batch.dispatch_date <= date_to)
    if product:
        b_stmt = b_stmt.where(Product.code == product)
    if line:
        b_stmt = b_stmt.where(Batch.line_id == line)

    batch_rows = db.execute(b_stmt).all()
    total_batches = len(batch_rows)
    matured_rows = [r for r in batch_rows if r.complaint_within_30d is not None]
    matured_count = len(matured_rows)
    positive_matured = sum(1 for r in matured_rows if r.complaint_within_30d == 1)
    rate_per_1000 = round((positive_matured / matured_count) * 1000, 2) if matured_count > 0 else None

    # Complaints count (filtered by complaint_date / product / line via optional batch)
    c_stmt = (
        select(
            Complaint.id,
            Complaint.category,
            Complaint.action_effectiveness,
            Complaint.root_cause_verified,
            Complaint.batch_id,
        )
        .join(Product, Complaint.product_id == Product.id)
        .outerjoin(Batch, Complaint.batch_id == Batch.id)
        .where(Complaint.workspace_id == workspace_id)
    )
    if date_from:
        c_stmt = c_stmt.where(Complaint.complaint_date >= date_from)
    if date_to:
        c_stmt = c_stmt.where(Complaint.complaint_date <= date_to)
    if product:
        c_stmt = c_stmt.where(Product.code == product)
    if line:
        c_stmt = c_stmt.where(Batch.line_id == line)

    comp_rows = db.execute(c_stmt).all()
    total_complaints = len(comp_rows)
    reviewed_actions = [r for r in comp_rows if r.action_effectiveness in ("Effective", "Ineffective")]
    ineffective_count = sum(1 for r in reviewed_actions if r.action_effectiveness == "Ineffective")
    ineffective_share = round(ineffective_count / len(reviewed_actions), 4) if reviewed_actions else None

    open_alerts = db.scalar(
        select(func.count(Alert.id)).where(Alert.workspace_id == workspace_id, Alert.state == "open")
    ) or 0
    open_actions = db.scalar(
        select(func.count(Action.id)).where(
            Action.workspace_id == workspace_id,
            Action.status.in_(["pending", "qa_approved", "in_progress"]),
        )
    ) or 0

    # Product x Line risk heatmap from matured batches
    cell_stats: dict[tuple[str, str], dict[str, int]] = defaultdict(lambda: {"matured": 0, "positives": 0})
    for r in matured_rows:
        key = (r.product_code, r.line_id)
        cell_stats[key]["matured"] += 1
        if r.complaint_within_30d == 1:
            cell_stats[key]["positives"] += 1

    heatmap = []
    for (prod_code, line_id), st in sorted(cell_stats.items()):
        m = st["matured"]
        pos = st["positives"]
        heatmap.append(
            {
                "product": prod_code,
                "line": line_id,
                "matured_batches": m,
                "positive_batches": pos,
                "rate_per_1000": round((pos / m) * 1000, 2) if m > 0 else None,
                "small_cohort": m < 30,
            }
        )

    # Category distribution
    cat_counts: dict[str, int] = defaultdict(int)
    for r in comp_rows:
        cat_counts[r.category or "Unknown"] += 1
    category_distribution = [
        {"category": k, "count": v}
        for k, v in sorted(cat_counts.items(), key=lambda x: x[1], reverse=True)
    ]

    # Data completeness summary
    linked_complaints = sum(1 for r in comp_rows if r.batch_id is not None)
    verified_causes = sum(1 for r in comp_rows if r.root_cause_verified)

    return {
        "kpis": {
            "total_complaints": total_complaints,
            "total_batches": total_batches,
            "matured_batches": matured_count,
            "positive_matured_batches": positive_matured,
            "complaints_per_1000_matured": rate_per_1000,
            "open_alerts": int(open_alerts),
            "open_actions": int(open_actions),
            "ineffective_action_share": ineffective_share,
            "ineffective_action_count": ineffective_count,
            "reviewed_action_count": len(reviewed_actions),
        },
        "heatmap": heatmap,
        "category_distribution": category_distribution,
        "data_completeness": {
            "matured_batch_pct": round((matured_count / total_batches) * 100, 1) if total_batches > 0 else 0.0,
            "linked_complaint_pct": round((linked_complaints / total_complaints) * 100, 1) if total_complaints > 0 else 0.0,
            "verified_root_cause_pct": round((verified_causes / total_complaints) * 100, 1) if total_complaints > 0 else 0.0,
        },
    }


def get_pareto(
    db: Session,
    workspace_id: int,
    group_by: str = "category",
    date_from: date | None = None,
    date_to: date | None = None,
    product: str | None = None,
    line: str | None = None,
) -> dict[str, Any]:
    """Compute Pareto descending counts and cumulative share (last item == 100% when non-empty)."""
    stmt = (
        select(
            Complaint.category,
            Product.code.label("product_code"),
            Customer.pseudonymous_code.label("customer_code"),
            Batch.line_id,
        )
        .join(Product, Complaint.product_id == Product.id)
        .join(Customer, Complaint.customer_id == Customer.id)
        .outerjoin(Batch, Complaint.batch_id == Batch.id)
        .where(Complaint.workspace_id == workspace_id)
    )
    if date_from:
        stmt = stmt.where(Complaint.complaint_date >= date_from)
    if date_to:
        stmt = stmt.where(Complaint.complaint_date <= date_to)
    if product:
        stmt = stmt.where(Product.code == product)
    if line:
        stmt = stmt.where(Batch.line_id == line)

    rows = db.execute(stmt).all()
    counts: dict[str, int] = defaultdict(int)
    for r in rows:
        if group_by == "product":
            key = r.product_code or "Unknown"
        elif group_by == "line":
            key = r.line_id or "Unknown"
        elif group_by == "customer":
            key = r.customer_code or "Unknown"
        else:
            key = r.category or "Unknown"
        counts[key] += 1

    total = sum(counts.values())
    sorted_items = sorted(counts.items(), key=lambda x: (-x[1], x[0]))
    items = []
    running = 0
    for idx, (label, cnt) in enumerate(sorted_items):
        running += cnt
        cum_pct = round((running / total) * 100, 2) if total > 0 else 0.0
        if idx == len(sorted_items) - 1 and total > 0:
            cum_pct = 100.0
        items.append(
            {
                "label": label,
                "count": cnt,
                "share_pct": round((cnt / total) * 100, 2) if total > 0 else 0.0,
                "cumulative_pct": cum_pct,
            }
        )

    return {"group_by": group_by, "total_complaints": total, "items": items}


def get_trends(
    db: Session,
    workspace_id: int,
    date_from: date | None = None,
    date_to: date | None = None,
    product: str | None = None,
    line: str | None = None,
) -> dict[str, Any]:
    """Monthly complaint counts (by complaint_date) and matured batch rates per 1,000 (by dispatch_date)."""
    b_stmt = (
        select(Batch.dispatch_date, Batch.complaint_within_30d)
        .join(Product, Batch.product_id == Product.id)
        .where(Batch.workspace_id == workspace_id, Batch.dispatch_date.is_not(None))
    )
    if date_from:
        b_stmt = b_stmt.where(Batch.dispatch_date >= date_from)
    if date_to:
        b_stmt = b_stmt.where(Batch.dispatch_date <= date_to)
    if product:
        b_stmt = b_stmt.where(Product.code == product)
    if line:
        b_stmt = b_stmt.where(Batch.line_id == line)

    batch_monthly: dict[str, dict[str, int]] = defaultdict(lambda: {"matured": 0, "positives": 0})
    for r in db.execute(b_stmt).all():
        ym = r.dispatch_date.strftime("%Y-%m")
        if r.complaint_within_30d is not None:
            batch_monthly[ym]["matured"] += 1
            if r.complaint_within_30d == 1:
                batch_monthly[ym]["positives"] += 1

    c_stmt = (
        select(Complaint.complaint_date)
        .join(Product, Complaint.product_id == Product.id)
        .outerjoin(Batch, Complaint.batch_id == Batch.id)
        .where(Complaint.workspace_id == workspace_id)
    )
    if date_from:
        c_stmt = c_stmt.where(Complaint.complaint_date >= date_from)
    if date_to:
        c_stmt = c_stmt.where(Complaint.complaint_date <= date_to)
    if product:
        c_stmt = c_stmt.where(Product.code == product)
    if line:
        c_stmt = c_stmt.where(Batch.line_id == line)

    comp_monthly: dict[str, int] = defaultdict(int)
    for r in db.execute(c_stmt).all():
        ym = r.complaint_date.strftime("%Y-%m")
        comp_monthly[ym] += 1

    all_months = sorted(set(batch_monthly.keys()) | set(comp_monthly.keys()))
    series = []
    for ym in all_months:
        bm = batch_monthly[ym]
        m = bm["matured"]
        pos = bm["positives"]
        series.append(
            {
                "month": ym,
                "complaint_count": comp_monthly[ym],
                "matured_batches": m,
                "positive_batches": pos,
                "rate_per_1000_matured": round((pos / m) * 1000, 2) if m > 0 else None,
            }
        )
    return {"series": series}


def get_recurrence_and_root_causes(
    db: Session,
    workspace_id: int,
    date_from: date | None = None,
    date_to: date | None = None,
    product: str | None = None,
    line: str | None = None,
    category: str | None = None,
) -> dict[str, Any]:
    """Rank recurring category-product-line-suspected_cause patterns with verified/ineffective stats."""
    # Baseline matured batch counts per (product, line)
    b_stmt = (
        select(Product.code.label("product_code"), Batch.line_id, Batch.complaint_within_30d)
        .join(Product, Batch.product_id == Product.id)
        .where(Batch.workspace_id == workspace_id, Batch.complaint_within_30d.is_not(None))
    )
    if date_from:
        b_stmt = b_stmt.where(Batch.dispatch_date >= date_from)
    if date_to:
        b_stmt = b_stmt.where(Batch.dispatch_date <= date_to)
    if product:
        b_stmt = b_stmt.where(Product.code == product)
    if line:
        b_stmt = b_stmt.where(Batch.line_id == line)

    pl_matured: dict[tuple[str, str], int] = defaultdict(int)
    for r in db.execute(b_stmt).all():
        pl_matured[(r.product_code, r.line_id)] += 1

    total_matured = sum(pl_matured.values())

    c_stmt = (
        select(
            Complaint.id,
            Complaint.external_complaint_id,
            Complaint.complaint_date,
            Complaint.category,
            Complaint.severity,
            Complaint.suspected_root_cause,
            Complaint.root_cause_verified,
            Complaint.corrective_action,
            Complaint.action_effectiveness,
            Product.code.label("product_code"),
            Batch.line_id,
        )
        .join(Product, Complaint.product_id == Product.id)
        .outerjoin(Batch, Complaint.batch_id == Batch.id)
        .where(Complaint.workspace_id == workspace_id)
    )
    if date_from:
        c_stmt = c_stmt.where(Complaint.complaint_date >= date_from)
    if date_to:
        c_stmt = c_stmt.where(Complaint.complaint_date <= date_to)
    if product:
        c_stmt = c_stmt.where(Product.code == product)
    if line:
        c_stmt = c_stmt.where(Batch.line_id == line)
    if category:
        c_stmt = c_stmt.where(Complaint.category == category)

    rows = db.execute(c_stmt).all()
    total_complaints = len(rows)
    baseline_rate = (total_complaints / total_matured) if total_matured > 0 else 0.0

    groups: dict[tuple[str, str, str, str], list[Any]] = defaultdict(list)
    for r in rows:
        key = (
            r.category or "Unknown",
            r.product_code or "Unknown",
            r.line_id or "Unknown",
            r.suspected_root_cause or "Under investigation",
        )
        groups[key].append(r)

    patterns = []
    for (cat, prod_code, line_id, cause), items in groups.items():
        support = len(items)
        cohort_matured = pl_matured.get((prod_code, line_id), 0)
        cohort_rate = (support / cohort_matured) if cohort_matured > 0 else None
        rate_diff_per_1000 = (
            round(((cohort_rate - baseline_rate) * 1000), 2) if cohort_rate is not None else None
        )
        verified_count = sum(1 for x in items if x.root_cause_verified)
        effective_count = sum(1 for x in items if x.action_effectiveness == "Effective")
        ineffective_count = sum(1 for x in items if x.action_effectiveness == "Ineffective")
        reviewed = effective_count + ineffective_count
        eff_rate = round((effective_count / reviewed) * 100, 1) if reviewed > 0 else None

        patterns.append(
            {
                "category": cat,
                "product": prod_code,
                "line": line_id,
                "suspected_root_cause": cause,
                "support": support,
                "cohort_matured_batches": cohort_matured,
                "rate_per_1000_matured": round(cohort_rate * 1000, 2) if cohort_rate is not None else None,
                "rate_diff_vs_baseline_per_1000": rate_diff_per_1000,
                "small_cohort": cohort_matured < 30,
                "verified_count": verified_count,
                "pending_verification_count": support - verified_count,
                "effective_actions": effective_count,
                "ineffective_actions": ineffective_count,
                "action_effectiveness_pct": eff_rate,
                "sample_complaints": [
                    {
                        "id": x.id,
                        "external_complaint_id": x.external_complaint_id,
                        "complaint_date": x.complaint_date.isoformat(),
                        "severity": x.severity,
                        "root_cause_verified": x.root_cause_verified,
                        "corrective_action": x.corrective_action,
                        "action_effectiveness": x.action_effectiveness,
                    }
                    for x in items[:5]
                ],
            }
        )

    patterns.sort(key=lambda p: (p["support"], p["rate_diff_vs_baseline_per_1000"] or 0), reverse=True)
    return {
        "baseline_rate_per_1000": round(baseline_rate * 1000, 2) if total_matured > 0 else None,
        "total_matured_batches": total_matured,
        "total_complaints": total_complaints,
        "patterns": patterns[:50],
        "disclaimer": "Associations and suspected causes are hypotheses for QA investigation, not causal proof.",
    }
