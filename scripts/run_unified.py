"""Unified single-port (http://localhost:3000) runner for ZeroDefect AI.

Modes:
  --dev   Checks dependencies, builds frontend if missing, runs `vite build --watch`
          (no second HTTP port), initializes DB if empty, and serves React + FastAPI on :3000.
  --prod  Checks dependencies, builds frontend if missing, initializes DB if empty,
          and serves React + FastAPI on :3000.
"""
from __future__ import annotations

import argparse
import os
import shutil
import signal
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT / "frontend"
DIST_INDEX = FRONTEND_DIR / "dist" / "index.html"
sys.path.insert(0, str(ROOT / "backend"))


def check_dependencies() -> None:
    if not (FRONTEND_DIR / "node_modules").exists():
        raise SystemExit(
            "[ERROR] frontend/node_modules not found. Run INSTALL_DEPENDENCIES.bat or 'cd frontend && npm install'."
        )
    for mod in ("fastapi", "uvicorn", "sqlalchemy", "sklearn", "pandas", "joblib"):
        try:
            __import__(mod)
        except ImportError as exc:
            raise SystemExit(
                f"[ERROR] Missing Python dependency '{mod}': {exc}. Run INSTALL_DEPENDENCIES.bat."
            )
    if not (ROOT / "models" / "risk_model.joblib").exists():
        raise SystemExit("[ERROR] Trained model models/risk_model.joblib not found.")


def ensure_frontend_built() -> None:
    if not DIST_INDEX.exists():
        print("[ZeroDefect AI] Building React frontend (frontend/dist)...")
        npm_cmd = shutil.which("npm") or "npm"
        subprocess.run([npm_cmd, "run", "build"], cwd=str(FRONTEND_DIR), check=True)


def ensure_db_initialized() -> None:
    from sqlalchemy import select
    from app.db import Base, SessionLocal, engine
    from app.models import Workspace

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        has_ws = db.scalar(select(Workspace.id).limit(1)) is not None

    if not has_ws:
        print("[ZeroDefect AI] Initializing database with synthetic seed & active model run...")
        subprocess.run([sys.executable, str(ROOT / "scripts" / "seed_db.py")], cwd=str(ROOT), check=True)
    else:
        print("[ZeroDefect AI] Existing database records preserved.")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["dev", "prod"], default="prod")
    args = parser.parse_args()

    check_dependencies()
    ensure_frontend_built()
    ensure_db_initialized()

    watch_proc = None
    if args.mode == "dev":
        npx_cmd = shutil.which("npx") or "npx"
        print("[ZeroDefect AI] Starting frontend file watcher (vite build --watch, no extra HTTP port)...")
        watch_proc = subprocess.Popen(
            [npx_cmd, "vite", "build", "--watch"],
            cwd=str(FRONTEND_DIR),
        )

    host = os.environ.get("APP_HOST", "127.0.0.1")
    port = os.environ.get("APP_PORT", "3000")
    print(f"[ZeroDefect AI] Starting unified server at http://localhost:{port} (API: /api, Docs: /docs)")

    def _cleanup(*_args):
        if watch_proc and watch_proc.poll() is None:
            watch_proc.terminate()

    signal.signal(signal.SIGINT, _cleanup)
    signal.signal(signal.SIGTERM, _cleanup)

    try:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--app-dir",
                str(ROOT / "backend"),
                "--host",
                host,
                "--port",
                str(port),
            ],
            cwd=str(ROOT),
            check=True,
        )
    finally:
        _cleanup()


if __name__ == "__main__":
    main()
