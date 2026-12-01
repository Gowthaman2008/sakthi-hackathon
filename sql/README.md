# Neon Browser SQL Editor — Seeding Instructions

Run these files **in exact order** inside **Neon Console → SQL Editor** (select your `neondb` database):

1. **`01_schema_and_setup.sql`** (`12 KB`)
   - Creates all 11 tables, constraints, and indexes (`CREATE TABLE IF NOT EXISTS`).
   - Inserts `Synthetic Demo (ABT-CPD Simulated)` and `Real Pilot Workspace`, all 6 products (`P01`–`P06`), all 24 pseudonymous customers (`C001`–`C024`), and registers the active `logistic_regression` model run (`threshold = 0.17`).
2. **`02_batches_part1.sql`** (`456 KB`) — Inserts batches `1–3,200`.
3. **`03_batches_part2.sql`** (`456 KB`) — Inserts batches `3,201–6,400`.
4. **`04_batches_part3.sql`** (`442 KB`) — Inserts batches `6,401–9,500`.
5. **`05_complaints.sql`** (`517 KB`) — Inserts all `1,877` linked complaints and the `DATABASE_SEEDED` audit event.
6. **`06_verify.sql`** (`727 B`) — Verifies exact row counts:
   - `workspaces`: `2`
   - `products`: `6`
   - `customers`: `24`
   - `batches_total`: `9,500` (`batches_positive`: `1,877`, `batches_negative`: `7,623`)
   - `complaints`: `1,877`
   - `model_runs_active`: `1`

All scripts use `BEGIN; ... COMMIT;` and `ON CONFLICT ... DO NOTHING`, so they are **idempotent** and safe to re-run without deleting or duplicating existing records.
