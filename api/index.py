"""Vercel Python Serverless Function entrypoint for ZeroDefect AI FastAPI backend."""
import sys
import traceback
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

try:
    from app.main import app  # noqa: E402, F401
except Exception as exc:  # pragma: no cover - diagnostic fallback if runtime import fails
    from fastapi import FastAPI
    from fastapi.responses import JSONResponse

    _err_msg = f"{type(exc).__name__}: {exc}"
    _err_tb = traceback.format_exc()
    app = FastAPI(title="ZeroDefect AI Startup Error")

    @app.api_route("/{path:path}", methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"])
    async def _startup_error(path: str):
        return JSONResponse(
            status_code=500,
            content={"detail": f"Backend startup failed: {_err_msg}", "traceback": _err_tb, "path": path},
        )
