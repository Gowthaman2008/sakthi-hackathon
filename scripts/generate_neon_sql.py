"""Generate Neon PostgreSQL-compatible, idempotent SQL seed files from supplied CSVs and metadata.

Outputs into sql/:
  01_schema_and_setup.sql   (DDL + workspaces + products + customers + active model_run)
  02_batches_part1.sql      (batches 1..3200)
  03_batches_part2.sql      (batches 3201..6400)
  04_batches_part3.sql      (batches 6401..9500)
  05_complaints.sql         (1877 complaints + audit event)
  06_verify.sql             (row-count & integrity verification queries)
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
SQL_DIR = ROOT / "sql"


def sql_str(val: str | None) -> str:
    if val is None or val == "":
        return "NULL"
    return "'" + val.replace("'", "''") + "'"


def generate_schema_and_setup(products: list[str], customers: list[str], baseline_json: dict) -> str:
    metrics_payload = {**baseline_json, "category_artifact_path": "models/category_model.joblib"}
    metrics_str = json.dumps(metrics_payload).replace("'", "''")
    threshold = float(baseline_json.get("threshold_selected_on_validation", 0.17))

    lines = [
        "-- ZeroDefect AI: Neon PostgreSQL Schema & Initial Setup (Idempotent)",
        "BEGIN;",
        "",
        """CREATE TABLE IF NOT EXISTS workspaces (
  id SERIAL PRIMARY KEY,
  name VARCHAR(120) NOT NULL UNIQUE,
  data_origin VARCHAR(32) NOT NULL DEFAULT 'SYNTHETIC',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT ck_workspace_origin CHECK (data_origin IN ('SYNTHETIC', 'REAL'))
);""",
        "",
        """CREATE TABLE IF NOT EXISTS products (
  id SERIAL PRIMARY KEY,
  workspace_id INTEGER NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  code VARCHAR(64) NOT NULL,
  name VARCHAR(128) NOT NULL,
  CONSTRAINT uq_product_ws_code UNIQUE (workspace_id, code)
);
CREATE INDEX IF NOT EXISTS ix_products_ws ON products(workspace_id);""",
        "",
        """CREATE TABLE IF NOT EXISTS customers (
  id SERIAL PRIMARY KEY,
  workspace_id INTEGER NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  pseudonymous_code VARCHAR(64) NOT NULL,
  CONSTRAINT uq_customer_ws_code UNIQUE (workspace_id, pseudonymous_code)
);
CREATE INDEX IF NOT EXISTS ix_customers_ws ON customers(workspace_id);""",
        "",
        """CREATE TABLE IF NOT EXISTS batches (
  id SERIAL PRIMARY KEY,
  workspace_id INTEGER NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  external_batch_id VARCHAR(64) NOT NULL,
  product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE RESTRICT,
  customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE RESTRICT,
  line_id VARCHAR(32) NOT NULL,
  supplier_id VARCHAR(32) NOT NULL,
  shift VARCHAR(16) NOT NULL,
  dispatch_date DATE,
  units_dispatched INTEGER NOT NULL,
  temp_deviation_z DOUBLE PRECISION NOT NULL,
  moisture_deviation_z DOUBLE PRECISION NOT NULL,
  weight_deviation_pct DOUBLE PRECISION NOT NULL,
  seal_defect_pct DOUBLE PRECISION NOT NULL,
  storage_days INTEGER NOT NULL,
  test_result VARCHAR(32) NOT NULL,
  observation_end DATE,
  complaint_within_30d INTEGER,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT uq_batch_ws_ext UNIQUE (workspace_id, external_batch_id),
  CONSTRAINT ck_batch_units_pos CHECK (units_dispatched > 0),
  CONSTRAINT ck_batch_weight_nonneg CHECK (weight_deviation_pct >= 0),
  CONSTRAINT ck_batch_seal_nonneg CHECK (seal_defect_pct >= 0),
  CONSTRAINT ck_batch_storage_nonneg CHECK (storage_days >= 0),
  CONSTRAINT ck_batch_target CHECK (complaint_within_30d IS NULL OR complaint_within_30d IN (0, 1))
);
CREATE INDEX IF NOT EXISTS ix_batches_ws_dispatch ON batches(workspace_id, dispatch_date);
CREATE INDEX IF NOT EXISTS ix_batches_ws_product ON batches(workspace_id, product_id);
CREATE INDEX IF NOT EXISTS ix_batches_ws_line ON batches(workspace_id, line_id);""",
        "",
        """CREATE TABLE IF NOT EXISTS complaints (
  id SERIAL PRIMARY KEY,
  workspace_id INTEGER NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  external_complaint_id VARCHAR(64) NOT NULL,
  batch_id INTEGER REFERENCES batches(id) ON DELETE SET NULL,
  complaint_date DATE NOT NULL,
  customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE RESTRICT,
  product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE RESTRICT,
  category VARCHAR(120) NOT NULL,
  complaint_text TEXT NOT NULL,
  severity VARCHAR(32) NOT NULL,
  suspected_root_cause VARCHAR(256) NOT NULL DEFAULT 'Under investigation',
  root_cause_verified BOOLEAN NOT NULL DEFAULT FALSE,
  corrective_action TEXT NOT NULL DEFAULT '',
  action_effectiveness VARCHAR(32) NOT NULL DEFAULT 'Pending',
  closed_date DATE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT uq_complaint_ws_ext UNIQUE (workspace_id, external_complaint_id),
  CONSTRAINT ck_complaint_severity CHECK (severity IN ('Low', 'Medium', 'High')),
  CONSTRAINT ck_complaint_eff CHECK (action_effectiveness IN ('Effective', 'Ineffective', 'Pending'))
);
CREATE INDEX IF NOT EXISTS ix_complaints_ws_date ON complaints(workspace_id, complaint_date);
CREATE INDEX IF NOT EXISTS ix_complaints_ws_cat ON complaints(workspace_id, category);
CREATE INDEX IF NOT EXISTS ix_complaints_ws_prod ON complaints(workspace_id, product_id);""",
        "",
        """CREATE TABLE IF NOT EXISTS model_runs (
  id SERIAL PRIMARY KEY,
  workspace_id INTEGER NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  algorithm VARCHAR(120) NOT NULL,
  trained_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  feature_schema_version VARCHAR(32) NOT NULL DEFAULT 'v1',
  data_hash VARCHAR(128) NOT NULL,
  train_window VARCHAR(128) NOT NULL,
  validation_window VARCHAR(128) NOT NULL,
  test_window VARCHAR(128) NOT NULL,
  metrics_json JSON NOT NULL,
  threshold DOUBLE PRECISION NOT NULL,
  artifact_path VARCHAR(256) NOT NULL,
  status VARCHAR(32) NOT NULL DEFAULT 'active',
  CONSTRAINT ck_model_run_status CHECK (status IN ('active', 'archived', 'failed'))
);
CREATE INDEX IF NOT EXISTS ix_model_runs_ws_status ON model_runs(workspace_id, status);""",
        "",
        """CREATE TABLE IF NOT EXISTS predictions (
  id SERIAL PRIMARY KEY,
  workspace_id INTEGER NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  batch_id INTEGER REFERENCES batches(id) ON DELETE SET NULL,
  model_run_id INTEGER NOT NULL REFERENCES model_runs(id) ON DELETE RESTRICT,
  scored_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  feature_snapshot_json JSON NOT NULL,
  probability DOUBLE PRECISION NOT NULL,
  conditional_categories_json JSON NOT NULL,
  contributions_json JSON NOT NULL,
  risk_band VARCHAR(32) NOT NULL,
  data_origin VARCHAR(32) NOT NULL DEFAULT 'SYNTHETIC'
);
CREATE INDEX IF NOT EXISTS ix_predictions_ws_scored ON predictions(workspace_id, scored_at);""",
        "",
        """CREATE TABLE IF NOT EXISTS alerts (
  id SERIAL PRIMARY KEY,
  workspace_id INTEGER NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  prediction_id INTEGER REFERENCES predictions(id) ON DELETE SET NULL,
  type VARCHAR(64) NOT NULL,
  severity VARCHAR(32) NOT NULL,
  title VARCHAR(200) NOT NULL,
  message TEXT NOT NULL,
  state VARCHAR(32) NOT NULL DEFAULT 'open',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  acknowledged_at TIMESTAMPTZ,
  acknowledged_by VARCHAR(120),
  resolved_at TIMESTAMPTZ,
  CONSTRAINT ck_alert_state CHECK (state IN ('open', 'acknowledged', 'resolved')),
  CONSTRAINT uq_alert_ws_pred_type UNIQUE (workspace_id, prediction_id, type)
);
CREATE INDEX IF NOT EXISTS ix_alerts_ws_state ON alerts(workspace_id, state);""",
        "",
        """CREATE TABLE IF NOT EXISTS actions (
  id SERIAL PRIMARY KEY,
  workspace_id INTEGER NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  alert_id INTEGER REFERENCES alerts(id) ON DELETE SET NULL,
  complaint_id INTEGER REFERENCES complaints(id) ON DELETE SET NULL,
  owner VARCHAR(120) NOT NULL,
  due_date DATE,
  type VARCHAR(64) NOT NULL DEFAULT 'Preventive QA Check',
  recommendation TEXT NOT NULL,
  evidence_json JSON NOT NULL DEFAULT '{}'::json,
  status VARCHAR(32) NOT NULL DEFAULT 'pending',
  qa_decision VARCHAR(32),
  completed_at TIMESTAMPTZ,
  effectiveness VARCHAR(32),
  effectiveness_checked_at TIMESTAMPTZ,
  notes TEXT NOT NULL DEFAULT '',
  CONSTRAINT ck_action_status CHECK (status IN ('pending', 'qa_approved', 'in_progress', 'completed', 'effectiveness_reviewed', 'rejected'))
);
CREATE INDEX IF NOT EXISTS ix_actions_ws_status ON actions(workspace_id, status);""",
        "",
        """CREATE TABLE IF NOT EXISTS imports (
  id SERIAL PRIMARY KEY,
  workspace_id INTEGER NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  filename VARCHAR(256) NOT NULL,
  status VARCHAR(32) NOT NULL DEFAULT 'preview',
  counts_json JSON NOT NULL DEFAULT '{}'::json,
  error_rows_json JSON NOT NULL DEFAULT '[]'::json,
  payload_json JSON NOT NULL DEFAULT '{}'::json,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_imports_ws ON imports(workspace_id);""",
        "",
        """CREATE TABLE IF NOT EXISTS audit_events (
  id SERIAL PRIMARY KEY,
  workspace_id INTEGER NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  actor VARCHAR(120) NOT NULL DEFAULT 'qa_demo_user',
  event_type VARCHAR(64) NOT NULL,
  entity_id VARCHAR(64) NOT NULL,
  details_json JSON NOT NULL DEFAULT '{}'::json,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_audit_ws_created ON audit_events(workspace_id, created_at);""",
        "",
        "-- Seed Workspaces (SYNTHETIC and REAL separated)",
        "INSERT INTO workspaces (name, data_origin) VALUES ('Synthetic Demo (ABT-CPD Simulated)', 'SYNTHETIC') ON CONFLICT (name) DO NOTHING;",
        "INSERT INTO workspaces (name, data_origin) VALUES ('Real Pilot Workspace', 'REAL') ON CONFLICT (name) DO NOTHING;",
        "",
        "-- Seed Products",
        "INSERT INTO products (workspace_id, code, name)",
        "SELECT w.id, v.code, 'Product ' || v.code",
        "FROM workspaces w",
        "CROSS JOIN (VALUES " + ", ".join(f"({sql_str(p)})" for p in sorted(products)) + ") AS v(code)",
        "WHERE w.data_origin = 'SYNTHETIC'",
        "ON CONFLICT (workspace_id, code) DO NOTHING;",
        "",
        "-- Seed Customers",
        "INSERT INTO customers (workspace_id, pseudonymous_code)",
        "SELECT w.id, v.code",
        "FROM workspaces w",
        "CROSS JOIN (VALUES " + ", ".join(f"({sql_str(c)})" for c in sorted(customers)) + ") AS v(code)",
        "WHERE w.data_origin = 'SYNTHETIC'",
        "ON CONFLICT (workspace_id, pseudonymous_code) DO NOTHING;",
        "",
        "-- Register Active ML Model Run",
        "INSERT INTO model_runs (workspace_id, algorithm, feature_schema_version, data_hash, train_window, validation_window, test_window, metrics_json, threshold, artifact_path, status)",
        f"SELECT w.id, 'logistic_regression', 'v1.0-predispatch-12', 'synthetic-seed-36', 'obs_end < 2022-01-01', '2022-01-01 <= dispatch < obs_end < 2024-01-01', 'dispatch >= 2024-01-01', '{metrics_str}'::json, {threshold}, 'models/risk_model.joblib', 'active'",
        "FROM workspaces w",
        "WHERE w.data_origin = 'SYNTHETIC'",
        "  AND NOT EXISTS (SELECT 1 FROM model_runs m WHERE m.workspace_id = w.id AND m.status = 'active');",
        "",
        "COMMIT;",
    ]
    return "\n".join(lines) + "\n"


def generate_batch_sql(rows: list[dict[str, str]], part_num: int) -> str:
    lines = [
        f"-- ZeroDefect AI: Synthetic Batches Part {part_num} ({len(rows)} rows)",
        "BEGIN;",
        "",
    ]
    chunk_size = 800
    for i in range(0, len(rows), chunk_size):
        chunk = rows[i : i + chunk_size]
        vals = []
        for r in chunk:
            d_date = f"{sql_str(r['dispatch_date'])}::date" if r["dispatch_date"] else "NULL"
            obs_end = f"{sql_str(r['observation_end'])}::date" if r["observation_end"] else "NULL"
            target = r["complaint_within_30d"] if r["complaint_within_30d"] != "" else "NULL"
            vals.append(
                f"({sql_str(r['batch_id'])}, {sql_str(r['product_id'])}, {sql_str(r['customer_id'])}, "
                f"{sql_str(r['line_id'])}, {sql_str(r['supplier_id'])}, {sql_str(r['shift'])}, "
                f"{d_date}, {int(r['units_dispatched'])}, {float(r['temp_deviation_z'])}, "
                f"{float(r['moisture_deviation_z'])}, {float(r['weight_deviation_pct'])}, "
                f"{float(r['seal_defect_pct'])}, {int(r['storage_days'])}, {sql_str(r['test_result'])}, "
                f"{obs_end}, {target})"
            )
        lines.extend(
            [
                "INSERT INTO batches (workspace_id, external_batch_id, product_id, customer_id, line_id, supplier_id, shift, dispatch_date, units_dispatched, temp_deviation_z, moisture_deviation_z, weight_deviation_pct, seal_defect_pct, storage_days, test_result, observation_end, complaint_within_30d)",
                "SELECT w.id, v.external_batch_id, p.id, c.id, v.line_id, v.supplier_id, v.shift, v.dispatch_date, v.units_dispatched, v.temp_deviation_z, v.moisture_deviation_z, v.weight_deviation_pct, v.seal_defect_pct, v.storage_days, v.test_result, v.observation_end, v.complaint_within_30d",
                "FROM (VALUES",
                "  " + ",\n  ".join(vals),
                ") AS v(external_batch_id, product_code, customer_code, line_id, supplier_id, shift, dispatch_date, units_dispatched, temp_deviation_z, moisture_deviation_z, weight_deviation_pct, seal_defect_pct, storage_days, test_result, observation_end, complaint_within_30d)",
                "JOIN workspaces w ON w.data_origin = 'SYNTHETIC'",
                "JOIN products p ON p.workspace_id = w.id AND p.code = v.product_code",
                "JOIN customers c ON c.workspace_id = w.id AND c.pseudonymous_code = v.customer_code",
                "ON CONFLICT (workspace_id, external_batch_id) DO NOTHING;",
                "",
            ]
        )
    lines.append("COMMIT;")
    return "\n".join(lines) + "\n"


def generate_complaints_sql(rows: list[dict[str, str]]) -> str:
    lines = [
        f"-- ZeroDefect AI: Synthetic Complaints ({len(rows)} rows) + Audit Event",
        "BEGIN;",
        "",
    ]
    chunk_size = 650
    for i in range(0, len(rows), chunk_size):
        chunk = rows[i : i + chunk_size]
        vals = []
        for r in chunk:
            c_date = f"{sql_str(r['complaint_date'])}::date"
            closed = f"{sql_str(r['closed_date'])}::date" if r["closed_date"] else "NULL::date"
            verified = "TRUE" if str(r["root_cause_verified"]).strip() == "1" else "FALSE"
            vals.append(
                f"({sql_str(r['complaint_id'])}, {sql_str(r['batch_id'])}, {c_date}, "
                f"{sql_str(r['customer_id'])}, {sql_str(r['product_id'])}, {sql_str(r['category'])}, "
                f"{sql_str(r['complaint_text'])}, {sql_str(r['severity'])}, "
                f"{sql_str(r['suspected_root_cause'])}, {verified}, "
                f"{sql_str(r['corrective_action'])}, {sql_str(r['action_effectiveness'])}, {closed})"
            )
        lines.extend(
            [
                "INSERT INTO complaints (workspace_id, external_complaint_id, batch_id, complaint_date, customer_id, product_id, category, complaint_text, severity, suspected_root_cause, root_cause_verified, corrective_action, action_effectiveness, closed_date)",
                "SELECT w.id, v.external_complaint_id, b.id, v.complaint_date, c.id, p.id, v.category, v.complaint_text, v.severity, v.suspected_root_cause, v.root_cause_verified, v.corrective_action, v.action_effectiveness, v.closed_date",
                "FROM (VALUES",
                "  " + ",\n  ".join(vals),
                ") AS v(external_complaint_id, batch_ext_id, complaint_date, customer_code, product_code, category, complaint_text, severity, suspected_root_cause, root_cause_verified, corrective_action, action_effectiveness, closed_date)",
                "JOIN workspaces w ON w.data_origin = 'SYNTHETIC'",
                "JOIN products p ON p.workspace_id = w.id AND p.code = v.product_code",
                "JOIN customers c ON c.workspace_id = w.id AND c.pseudonymous_code = v.customer_code",
                "LEFT JOIN batches b ON b.workspace_id = w.id AND b.external_batch_id = v.batch_ext_id",
                "ON CONFLICT (workspace_id, external_complaint_id) DO NOTHING;",
                "",
            ]
        )

    lines.extend(
        [
            "INSERT INTO audit_events (workspace_id, actor, event_type, entity_id, details_json)",
            "SELECT w.id, 'neon_sql_seed', 'DATABASE_SEEDED', w.id::text, '{\"batches\": 9500, \"complaints\": 1877}'::json",
            "FROM workspaces w",
            "WHERE w.data_origin = 'SYNTHETIC'",
            "  AND NOT EXISTS (SELECT 1 FROM audit_events a WHERE a.workspace_id = w.id AND a.event_type = 'DATABASE_SEEDED');",
            "",
            "COMMIT;",
        ]
    )
    return "\n".join(lines) + "\n"


def generate_verify_sql() -> str:
    return """-- ZeroDefect AI: Verification Queries for Neon SQL Editor
SELECT 'workspaces' AS table_name, COUNT(*) AS row_count FROM workspaces
UNION ALL SELECT 'products', COUNT(*) FROM products
UNION ALL SELECT 'customers', COUNT(*) FROM customers
UNION ALL SELECT 'batches_total', COUNT(*) FROM batches
UNION ALL SELECT 'batches_positive', COUNT(*) FROM batches WHERE complaint_within_30d = 1
UNION ALL SELECT 'batches_negative', COUNT(*) FROM batches WHERE complaint_within_30d = 0
UNION ALL SELECT 'complaints', COUNT(*) FROM complaints
UNION ALL SELECT 'model_runs_active', COUNT(*) FROM model_runs WHERE status = 'active'
UNION ALL SELECT 'alerts', COUNT(*) FROM alerts
UNION ALL SELECT 'actions', COUNT(*) FROM actions;
"""


def main():
    SQL_DIR.mkdir(exist_ok=True)
    with (DATA_DIR / "batches.csv").open("r", encoding="utf-8") as f:
        batches = list(csv.DictReader(f))
    with (DATA_DIR / "complaints.csv").open("r", encoding="utf-8") as f:
        complaints = list(csv.DictReader(f))
    baseline = json.loads((DATA_DIR / "baseline_results.json").read_text(encoding="utf-8"))

    products = sorted({r["product_id"].strip() for r in batches})
    customers = sorted({r["customer_id"].strip() for r in batches})

    (SQL_DIR / "01_schema_and_setup.sql").write_text(
        generate_schema_and_setup(products, customers, baseline), encoding="utf-8"
    )
    (SQL_DIR / "02_batches_part1.sql").write_text(generate_batch_sql(batches[:3200], 1), encoding="utf-8")
    (SQL_DIR / "03_batches_part2.sql").write_text(generate_batch_sql(batches[3200:6400], 2), encoding="utf-8")
    (SQL_DIR / "04_batches_part3.sql").write_text(generate_batch_sql(batches[6400:], 3), encoding="utf-8")
    (SQL_DIR / "05_complaints.sql").write_text(generate_complaints_sql(complaints), encoding="utf-8")
    (SQL_DIR / "06_verify.sql").write_text(generate_verify_sql(), encoding="utf-8")

    print(f"Generated SQL files in {SQL_DIR} (batches={len(batches)}, complaints={len(complaints)})")


if __name__ == "__main__":
    main()
