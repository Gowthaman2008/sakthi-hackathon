"""Automatic, idempotent SQLite-to-PostgreSQL (Neon) migration script.

Usage:
  set DATABASE_URL=postgresql://user:pass@host/db?sslmode=require
  python scripts/migrate_sqlite_to_postgres.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import create_engine, select, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.config import _normalize_db_url  # noqa: E402
from app.db import Base  # noqa: E402
from app.models import (  # noqa: E402
    Action,
    Alert,
    AuditEvent,
    Batch,
    Complaint,
    Customer,
    ImportJob,
    ModelRun,
    Prediction,
    Product,
    Workspace,
)

TABLES_IN_ORDER = [
    Workspace,
    Product,
    Customer,
    Batch,
    Complaint,
    ModelRun,
    Prediction,
    Alert,
    Action,
    ImportJob,
    AuditEvent,
]


def migrate(sqlite_path: Path, pg_url: str) -> None:
    if not sqlite_path.exists():
        raise FileNotFoundError(f"Local SQLite database not found at {sqlite_path}")
    if not pg_url or pg_url.startswith("sqlite"):
        raise ValueError("Target DATABASE_URL must be a PostgreSQL connection string.")

    src_engine = create_engine(f"sqlite:///{sqlite_path.as_posix()}", future=True)
    dst_engine = create_engine(_normalize_db_url(pg_url), future=True)

    # Ensure schema exists in PostgreSQL
    Base.metadata.create_all(bind=dst_engine)

    with Session(src_engine) as src, Session(dst_engine) as dst:
        for model_cls in TABLES_IN_ORDER:
            table_name = model_cls.__tablename__
            existing_ids = set(dst.scalars(select(model_cls.id)).all())
            rows = src.scalars(select(model_cls).order_by(model_cls.id)).all()

            inserted = 0
            for row in rows:
                if row.id in existing_ids:
                    continue
                data = {col.name: getattr(row, col.name) for col in model_cls.__table__.columns}
                # Normalize model artifact paths to relative POSIX paths for Linux/Vercel
                if model_cls is ModelRun and data.get("artifact_path"):
                    data["artifact_path"] = f"models/{Path(data['artifact_path']).name}"
                if model_cls is ModelRun and isinstance(data.get("metrics_json"), dict):
                    cat_p = data["metrics_json"].get("category_artifact_path")
                    if cat_p:
                        data["metrics_json"] = {
                            **data["metrics_json"],
                            "category_artifact_path": f"models/{Path(cat_p).name}",
                        }
                dst.add(model_cls(**data))
                inserted += 1

            dst.commit()

            # Reset PostgreSQL sequence so future inserts don't collide
            seq_sql = text(
                f"SELECT setval(pg_get_serial_sequence('{table_name}', 'id'), "
                f"COALESCE((SELECT MAX(id) FROM {table_name}), 1), true)"
            )
            dst.execute(seq_sql)
            dst.commit()
            print(f"[{table_name}] source={len(rows)}, newly_migrated={inserted}, skipped_existing={len(rows) - inserted}")

    print("SQLite -> PostgreSQL migration completed successfully.")


if __name__ == "__main__":
    target_url = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL") or ""
    migrate(ROOT / "zerodefect.db", target_url)
