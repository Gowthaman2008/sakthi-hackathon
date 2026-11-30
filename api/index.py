"""Vercel Python Serverless Function entrypoint for ZeroDefect AI FastAPI backend."""
import logging
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

logger = logging.getLogger("zerodefect.api")

try:
    from app.main import app  # noqa: E402, F401
except Exception:  # pragma: no cover - safe diagnostic fallback if runtime import fails
    from fastapi import FastAPI
    from fastapi.responses import JSONResponse

    logger.exception("Failed to initialize ZeroDefect AI FastAPI backend")
    app = FastAPI(title="ZeroDefect AI Startup Error")

    @app.api_route("/{path:path}", methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"])
    async def _startup_error(path: str):
        return JSONResponse(
            status_code=503,
            content={"detail": "Backend service failed to initialize. Check server logs for details."},
        )
