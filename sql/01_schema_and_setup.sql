-- ZeroDefect AI: Neon PostgreSQL Schema & Initial Setup (Idempotent)
BEGIN;

CREATE TABLE IF NOT EXISTS workspaces (
  id SERIAL PRIMARY KEY,
  name VARCHAR(120) NOT NULL UNIQUE,
  data_origin VARCHAR(32) NOT NULL DEFAULT 'SYNTHETIC',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT ck_workspace_origin CHECK (data_origin IN ('SYNTHETIC', 'REAL'))
);

CREATE TABLE IF NOT EXISTS products (
  id SERIAL PRIMARY KEY,
  workspace_id INTEGER NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  code VARCHAR(64) NOT NULL,
  name VARCHAR(128) NOT NULL,
  CONSTRAINT uq_product_ws_code UNIQUE (workspace_id, code)
);
CREATE INDEX IF NOT EXISTS ix_products_ws ON products(workspace_id);

CREATE TABLE IF NOT EXISTS customers (
  id SERIAL PRIMARY KEY,
  workspace_id INTEGER NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  pseudonymous_code VARCHAR(64) NOT NULL,
  CONSTRAINT uq_customer_ws_code UNIQUE (workspace_id, pseudonymous_code)
);
CREATE INDEX IF NOT EXISTS ix_customers_ws ON customers(workspace_id);

CREATE TABLE IF NOT EXISTS batches (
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
CREATE INDEX IF NOT EXISTS ix_batches_ws_line ON batches(workspace_id, line_id);

CREATE TABLE IF NOT EXISTS complaints (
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
CREATE INDEX IF NOT EXISTS ix_complaints_ws_prod ON complaints(workspace_id, product_id);

CREATE TABLE IF NOT EXISTS model_runs (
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
CREATE INDEX IF NOT EXISTS ix_model_runs_ws_status ON model_runs(workspace_id, status);

CREATE TABLE IF NOT EXISTS predictions (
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
CREATE INDEX IF NOT EXISTS ix_predictions_ws_scored ON predictions(workspace_id, scored_at);

CREATE TABLE IF NOT EXISTS alerts (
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
CREATE INDEX IF NOT EXISTS ix_alerts_ws_state ON alerts(workspace_id, state);

CREATE TABLE IF NOT EXISTS actions (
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
CREATE INDEX IF NOT EXISTS ix_actions_ws_status ON actions(workspace_id, status);

CREATE TABLE IF NOT EXISTS imports (
  id SERIAL PRIMARY KEY,
  workspace_id INTEGER NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  filename VARCHAR(256) NOT NULL,
  status VARCHAR(32) NOT NULL DEFAULT 'preview',
  counts_json JSON NOT NULL DEFAULT '{}'::json,
  error_rows_json JSON NOT NULL DEFAULT '[]'::json,
  payload_json JSON NOT NULL DEFAULT '{}'::json,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_imports_ws ON imports(workspace_id);

CREATE TABLE IF NOT EXISTS audit_events (
  id SERIAL PRIMARY KEY,
  workspace_id INTEGER NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  actor VARCHAR(120) NOT NULL DEFAULT 'qa_demo_user',
  event_type VARCHAR(64) NOT NULL,
  entity_id VARCHAR(64) NOT NULL,
  details_json JSON NOT NULL DEFAULT '{}'::json,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_audit_ws_created ON audit_events(workspace_id, created_at);

-- Seed Workspaces (SYNTHETIC and REAL separated)
INSERT INTO workspaces (name, data_origin) VALUES ('Synthetic Demo (ABT-CPD Simulated)', 'SYNTHETIC') ON CONFLICT (name) DO NOTHING;
INSERT INTO workspaces (name, data_origin) VALUES ('Real Pilot Workspace', 'REAL') ON CONFLICT (name) DO NOTHING;

-- Seed Products
INSERT INTO products (workspace_id, code, name)
SELECT w.id, v.code, 'Product ' || v.code
FROM workspaces w
CROSS JOIN (VALUES ('P01'), ('P02'), ('P03'), ('P04'), ('P05'), ('P06')) AS v(code)
WHERE w.data_origin = 'SYNTHETIC'
ON CONFLICT (workspace_id, code) DO NOTHING;

-- Seed Customers
INSERT INTO customers (workspace_id, pseudonymous_code)
SELECT w.id, v.code
FROM workspaces w
CROSS JOIN (VALUES ('C001'), ('C002'), ('C003'), ('C004'), ('C005'), ('C006'), ('C007'), ('C008'), ('C009'), ('C010'), ('C011'), ('C012'), ('C013'), ('C014'), ('C015'), ('C016'), ('C017'), ('C018'), ('C019'), ('C020'), ('C021'), ('C022'), ('C023'), ('C024')) AS v(code)
WHERE w.data_origin = 'SYNTHETIC'
ON CONFLICT (workspace_id, pseudonymous_code) DO NOTHING;

-- Register Active ML Model Run
INSERT INTO model_runs (workspace_id, algorithm, feature_schema_version, data_hash, train_window, validation_window, test_window, metrics_json, threshold, artifact_path, status)
SELECT w.id, 'logistic_regression', 'v1.0-predispatch-12', 'synthetic-seed-36', 'obs_end < 2022-01-01', '2022-01-01 <= dispatch < obs_end < 2024-01-01', 'dispatch >= 2024-01-01', '{"data_origin": "SYNTHETIC", "model": "logistic regression", "split": {"train": 7450, "validation": 963, "test": 1000, "train_end": "outcome observed before 2022-01-01", "validation_end": "outcome observed before 2024-01-01", "test_dispatch": "2024\u20132025"}, "threshold_selected_on_validation": 0.16999999999999998, "test": {"roc_auc": 0.6897335932423652, "pr_auc_average_precision": 0.37801512776206647, "positive_prevalence": 0.19, "brier": 0.14199098896400936, "precision": 0.2766393442622951, "recall": 0.7105263157894737, "f1": 0.39823008849557523, "confusion_matrix_tn_fp_fn_tp": [457, 353, 55, 135]}, "demo": {"baseline": {"risk_30d": 0.036890705800072345, "alert": false, "conditional_categories": [{"category": "Sensory characteristics", "probability_given_complaint": 0.2159470344869319}, {"category": "Packaging", "probability_given_complaint": 0.18594032788774167}, {"category": "Quality deviation", "probability_given_complaint": 0.17630890756967976}], "top_positive_log_odds_contributions": [{"feature": "cat__product_id_P04", "contribution": 0.16200585637191692}, {"feature": "num__units_dispatched", "contribution": 0.02183956134602803}, {"feature": "cat__shift_B", "contribution": -0.0}]}, "elevated_risk": {"risk_30d": 0.9695897692926755, "alert": true, "conditional_categories": [{"category": "Packaging", "probability_given_complaint": 0.3385679659888684}, {"category": "Weight / quantity", "probability_given_complaint": 0.25686181870693964}, {"category": "Sensory characteristics", "probability_given_complaint": 0.13958879592858914}], "top_positive_log_odds_contributions": [{"feature": "num__seal_defect_pct", "contribution": 1.4184929257229146}, {"feature": "num__weight_deviation_pct", "contribution": 0.9061726875458433}, {"feature": "num__temp_deviation_z", "contribution": 0.7140058208639586}]}}, "limitation": "Only synthetic data, designed correlations, no real-world validation. Conditional category model is demonstrative and not independently evaluated.", "category_artifact_path": "models/category_model.joblib"}'::json, 0.16999999999999998, 'models/risk_model.joblib', 'active'
FROM workspaces w
WHERE w.data_origin = 'SYNTHETIC'
  AND NOT EXISTS (SELECT 1 FROM model_runs m WHERE m.workspace_id = w.id AND m.status = 'active');

COMMIT;
