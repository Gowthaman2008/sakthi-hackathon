# ZeroDefect AI — Unified GitHub + Vercel + Neon PostgreSQL Deployment Guide

Deploy the entire **ZeroDefect AI** full-stack application (React/Vite frontend + FastAPI Python Serverless Functions + scikit-learn ML inference + Neon PostgreSQL) as **one GitHub repository**, **one Vercel project**, and **one public URL**.

---

## 1. Architecture Overview
- **Frontend**: React + Vite + TypeScript (`frontend/dist`) served as static assets via Vercel CDN, with SPA fallback rewrites to `/index.html`.
- **Backend & ML**: FastAPI (`backend/app/main.py`) exposed via Vercel Python Function entrypoint `api/index.py` at `/api/*` (same origin — zero CORS issues, no separate backend host).
- **ML Artifacts**: Pre-trained `models/*.joblib` (`risk_model.joblib`, `category_model.joblib`, `text_classifier_ws1.joblib`, plus run artifacts) bundled in `api/index.py` and cached lazily in memory per warm container.
- **Database**: Neon Serverless PostgreSQL via `DATABASE_URL` (`NullPool` connection pooling on Vercel). Local SQLite (`zerodefect.db`) remains supported for offline local development.

---

## 2. Step-by-Step Deployment

### Step 1: Push Repository to GitHub
Ensure `.env`, `zerodefect.db`, `.venv/`, and `frontend/node_modules/` are ignored (already configured in `.gitignore` and `.vercelignore`), then push to GitHub:
```bash
git init
git add .
git commit -m "ZeroDefect AI unified Vercel + Neon PostgreSQL"
git branch -M main
git remote add origin https://github.com/<your-org>/<your-repo>.git
git push -u origin main
```

### Step 2: Import into Vercel (One Project)
1. Go to **Vercel Dashboard → Add New → Project**.
2. Import your GitHub repository.
3. Verify the project settings (auto-detected from `vercel.json`):
   - **Framework Preset**: `Other` (or `Vite` — `vercel.json` overrides build & output)
   - **Root Directory**: `./` (repository root)
   - **Build Command**: `cd frontend && npm ci && npm run build`
   - **Output Directory**: `frontend/dist`

### Step 3: Connect Neon PostgreSQL via Vercel Marketplace
1. In your Vercel Project, go to **Storage** (or **Integrations → Marketplace**).
2. Add **Neon** (Serverless Postgres) and connect it to the project.
3. Vercel automatically injects `DATABASE_URL` (and `POSTGRES_URL`) into your project's Environment Variables.
4. Confirm in **Project → Settings → Environment Variables**:
   - `DATABASE_URL` (injected by Neon, `postgresql://...?sslmode=require`)
   - `VITE_API_URL` (leave unset or empty for same-origin `/api/...`)
   - `MAX_UPLOAD_MB` = `4` (recommended for Vercel's 4.5 MB serverless payload limit)

### Step 4: Initialize & Seed Neon PostgreSQL (or Migrate Existing SQLite Data)
From your local machine (with the Neon `DATABASE_URL` copied from Vercel):

**Option A — Fresh Idempotent Seed (9,500 batches + 1,877 complaints + active ML model run):**
```powershell
$env:DATABASE_URL="postgresql://user:pass@ep-xxxx.neon.tech/neondb?sslmode=require"
.\.venv\Scripts\python.exe scripts\seed_db.py
```

**Option B — Migrate Existing Local SQLite (`zerodefect.db`) Including Custom Predictions, Alerts & Actions:**
```powershell
$env:DATABASE_URL="postgresql://user:pass@ep-xxxx.neon.tech/neondb?sslmode=require"
.\.venv\Scripts\python.exe scripts\migrate_sqlite_to_postgres.py
```
Both scripts are **idempotent** and safe to re-run without creating duplicate records.

### Step 5: Deploy & Verify
1. Click **Deploy** in Vercel (or push a commit to `main`).
2. Visit your single public Vercel URL:
   - App: `https://<your-project>.vercel.app/`
   - Health: `https://<your-project>.vercel.app/api/readiness`
   - API Docs: `https://<your-project>.vercel.app/docs`

---

## 3. Serverless Notes & Model Retraining
- **Offline Training**: In serverless production (`VERCEL=1`), `POST /api/models/train` returns `501` because serverless filesystems are ephemeral. Train/retrain models offline with `python scripts/train_models.py`, commit the updated `models/*.joblib` artifacts, and push to GitHub to redeploy.
- **CSV Upload Limit**: Vercel Serverless Functions enforce a `4.5 MB` request body limit; `MAX_UPLOAD_MB=4` is configured by default.
