# ZeroDefect AI — Implementation Plan
**Cybertrons | Sakthi Hackathon 2.0 | PS-036 | Round 2**

> **Notice:** All supplied data is **SYNTHETIC DEMO DATA** (9,500 simulated batches and 1,877 simulated complaints across 2007–2025). No actual ABT-CPD company records or industrial validation are included.

## 1. Architecture Overview
ZeroDefect AI is a local-first, offline-capable industrial quality intelligence application built with a decoupled FastAPI backend and React + Vite + TypeScript frontend:

- **Frontend (`frontend/`)**: React 19 / TypeScript, Vite, Tailwind CSS (`@tailwindcss/vite`), React Router, TanStack Query, React Hook Form + Zod, Recharts, Lucide Icons.
- **Backend (`backend/`)**: FastAPI, Uvicorn, SQLAlchemy 2.0, Alembic, Pydantic v2, Pandas, NumPy, scikit-learn, joblib, openpyxl.
- **Database**: SQLite (`zerodefect.db` by default, zero-config, FK-enforced via `PRAGMA foreign_keys=ON`), optional PostgreSQL via `DATABASE_URL`.
- **ML Pipelines (`models/` + `backend/app/ml/`)**:
  1. **Pre-Dispatch Risk Model**: Chronological train (`observation_end < 2022-01-01`), validation (`dispatch_date >= 2022-01-01` & `observation_end < 2024-01-01`), test (`dispatch_date >= 2024-01-01`) with 87 immature boundary records purged. Uses ONLY 12 pre-dispatch features (6 categorical, 6 numeric with `abs(temp_deviation_z)` and `abs(moisture_deviation_z)`). LogisticRegression + StandardScaler/OneHotEncoder pipeline. Threshold selected via validation F1.
  2. **Conditional Category Model**: Separate multiclass LogisticRegression trained on positive historical training batches using pre-dispatch features only, predicting $P(\text{category} \mid \text{complaint})$.
  3. **Complaint Text Classifier**: TF-IDF (word + character n-grams) + LogisticRegression trained on historical complaint text to suggest top-3 categories with confidence and "Needs review" flag when below threshold.
  4. **Exploratory Text Clustering**: TF-IDF + KMeans for recurring complaint themes labeled by top terms.
- **Security & Data Governance**:
  - Local-only default bind (`127.0.0.1`), CORS restricted to configured local origins.
  - Separate `SYNTHETIC` and `REAL` workspaces; never mixed in metrics or training by default.
  - CSV/XLSX formula-injection neutralization on exports (`=`, `+`, `-`, `@`, `\t`, `\r` prefixed with `'`).
  - Untrusted joblib deserialization prohibited; only load artifacts registered in `model_runs` created by our own pipeline.

## 2. Repository File Tree
```text
d:\Hackathon\
├── .env.example
├── .gitignore
├── IMPLEMENTATION_PLAN.md
├── README.md
├── requirements-ml.txt
├── requirements-lock.txt
├── generate_data.py
├── train_baseline.py
├── data/
│   ├── DATA_DICTIONARY.md
│   ├── baseline_results.json
│   ├── batches.csv
│   ├── complaints.csv
│   ├── dataset_summary.json
│   └── demo_scenarios.json
├── models/
│   ├── risk_model.joblib
│   ├── category_model.joblib
│   └── text_classifier.joblib
├── scripts/
│   ├── seed_db.py
│   ├── train_models.py
│   └── verify_demo.py
├── backend/
│   ├── alembic.ini
│   ├── alembic/
│   │   ├── env.py
│   │   └── versions/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── db.py
│   │   ├── models.py
│   │   ├── schemas.py
│   │   ├── ml/
│   │   │   ├── __init__.py
│   │   │   ├── pipeline.py
│   │   │   ├── text_classifier.py
│   │   │   └── recommendations.py
│   │   ├── routers/
│   │   │   ├── __init__.py
│   │   │   ├── health.py
│   │   │   ├── workspaces.py
│   │   │   ├── dashboard.py
│   │   │   ├── analytics.py
│   │   │   ├── complaints.py
│   │   │   ├── batches.py
│   │   │   ├── imports.py
│   │   │   ├── predictions.py
│   │   │   ├── models_router.py
│   │   │   ├── alerts.py
│   │   │   ├── actions.py
│   │   │   ├── reports.py
│   │   │   └── audit.py
│   │   ├── services/
│   │   │   ├── __init__.py
│   │   │   ├── import_service.py
│   │   │   └── analytics_service.py
│   │   └── security/
│   │       ├── __init__.py
│   │       └── sanitize.py
│   └── tests/
│       ├── conftest.py
│       ├── test_ml_leakage_and_splits.py
│       ├── test_api_analytics.py
│       ├── test_imports.py
│       ├── test_predictions_alerts_actions.py
│       └── test_complaints_and_reports.py
└── frontend/
    ├── package.json
    ├── vite.config.ts
    ├── index.html
    └── src/
        ├── main.tsx
        ├── App.tsx
        ├── styles/index.css
        ├── types/api.ts
        ├── lib/api.ts
        ├── components/
        │   ├── Layout.tsx
        │   ├── SyntheticBanner.tsx
        │   └── StatusBadge.tsx
        ├── features/
        │   └── workspace/WorkspaceContext.tsx
        └── pages/
            ├── OverviewPage.tsx
            ├── ComplaintsPage.tsx
            ├── RootCausePage.tsx
            ├── RiskPredictorPage.tsx
            ├── AlertsPage.tsx
            ├── ActionsPage.tsx
            ├── ImportPage.tsx
            ├── ModelLabPage.tsx
            └── ReportsPage.tsx
```

## 3. Database Schema
- `workspaces(id, name, data_origin, created_at)`
- `products(id, workspace_id, code, name)` — unique `(workspace_id, code)`
- `customers(id, workspace_id, pseudonymous_code)` — unique `(workspace_id, pseudonymous_code)`
- `batches(id, workspace_id, external_batch_id, product_id, customer_id, line_id, supplier_id, shift, dispatch_date, units_dispatched, temp_deviation_z, moisture_deviation_z, weight_deviation_pct, seal_defect_pct, storage_days, test_result, observation_end, complaint_within_30d, created_at, updated_at)` — unique `(workspace_id, external_batch_id)`
- `complaints(id, workspace_id, external_complaint_id, batch_id, complaint_date, customer_id, product_id, category, complaint_text, severity, suspected_root_cause, root_cause_verified, corrective_action, action_effectiveness, closed_date, created_at)` — unique `(workspace_id, external_complaint_id)`
- `model_runs(id, workspace_id, algorithm, trained_at, feature_schema_version, data_hash, train_window, validation_window, test_window, metrics_json, threshold, artifact_path, status)`
- `predictions(id, workspace_id, batch_id, model_run_id, scored_at, feature_snapshot_json, probability, conditional_categories_json, contributions_json, risk_band, data_origin)`
- `alerts(id, workspace_id, prediction_id, type, severity, title, message, state, created_at, acknowledged_at, acknowledged_by, resolved_at)` — unique/idempotent per `(workspace_id, prediction_id, type)` when `prediction_id` is set
- `actions(id, workspace_id, alert_id, complaint_id, owner, due_date, type, recommendation, evidence_json, status, qa_decision, completed_at, effectiveness, effectiveness_checked_at, notes)`
- `imports(id, workspace_id, filename, status, counts_json, error_rows_json, created_at)`
- `audit_events(id, workspace_id, actor, event_type, entity_id, details_json, created_at)`

## 4. API Contract Summary
- `GET /api/health`, `GET /api/readiness`
- `GET /api/workspaces`, `POST /api/workspaces`
- `GET /api/dashboard?workspace_id&from&to&product&line`
- `GET /api/analytics/pareto?workspace_id&group_by=category&from&to&product&line`
- `GET /api/analytics/trends?workspace_id&from&to&product&line`
- `GET /api/analytics/recurrence?workspace_id&from&to&product&line`
- `GET /api/analytics/root-causes?workspace_id&from&to&product&line&category`
- `GET /api/analytics/clusters?workspace_id`
- `GET /api/complaints`, `POST /api/complaints`, `PATCH /api/complaints/{id}`
- `POST /api/classify`
- `GET /api/batches`, `POST /api/batches`, `PATCH /api/batches/{id}`
- `POST /api/imports/preview`, `POST /api/imports/{id}/commit`, `GET /api/imports/{id}/errors`, `GET /api/imports`
- `POST /api/predictions`, `POST /api/predictions/compare`, `GET /api/predictions/{id}`, `GET /api/demo-scenarios`
- `GET /api/models`, `POST /api/models/train`, `GET /api/models/{id}/metrics`, `POST /api/models/{id}/activate`
- `GET /api/alerts`, `PATCH /api/alerts/{id}`
- `GET /api/actions`, `POST /api/actions`, `PATCH /api/actions/{id}`, `POST /api/actions/{id}/review-effectiveness`
- `GET /api/reports/export?workspace_id&format=csv`
- `GET /api/audit?workspace_id`

## 5. Acceptance Tests & Execution Phases
1. **Phase 1**: Config (`.env.example`, `.gitignore`), Python `.venv` setup, install packages, verify `train_baseline.py` metrics.
2. **Phase 2**: SQLAlchemy schema, Alembic initial migration, `scripts/seed_db.py` (idempotent 9,500 batches + 1,877 complaints), `scripts/train_models.py` (registers `model_runs` + trains text classifier).
3. **Phase 3**: FastAPI routers, services, ML inference, import validation, alert-to-action lifecycle, audit trail, and `pytest` suite covering leakage prevention, time splits, denominators, import validation, scoring, alert idempotency, action transitions, and exports.
4. **Phase 4**: React + Vite + Tailwind frontend with persistent `SYNTHETIC DEMO DATA` banner, Overview, Complaints, Root Cause, Risk Predictor (with Baseline/Elevated presets & What-If Compare), Alerts, Corrective Actions, Data Import, Model Lab, and Reports.
5. **Phase 5**: Full verification: `pytest`, `npm run build`, `scripts/verify_demo.py`, and Playwright E2E happy-path at `1440px` and `390px`.
