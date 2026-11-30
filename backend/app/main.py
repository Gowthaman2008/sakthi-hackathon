"""FastAPI application entrypoint (unified local server + Vercel Python Function)."""
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .db import Base, engine
from .routers import (
    actions,
    alerts,
    analytics,
    audit,
    batches,
    complaints,
    dashboard,
    health,
    imports,
    models_router,
    predictions,
    reports,
    workspaces,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _app.state.db_init_error = None
    try:
        Base.metadata.create_all(bind=engine)
    except Exception as exc:
        _app.state.db_init_error = str(exc)
    yield


app = FastAPI(
    title="ZeroDefect AI API",
    description="Predict. Prevent. Protect. — Unified local & Vercel industrial quality intelligence prototype.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(workspaces.router)
app.include_router(dashboard.router)
app.include_router(analytics.router)
app.include_router(complaints.router)
app.include_router(batches.router)
app.include_router(imports.router)
app.include_router(predictions.router)
app.include_router(models_router.router)
app.include_router(alerts.router)
app.include_router(actions.router)
app.include_router(reports.router)
app.include_router(audit.router)

# Serve built React SPA on the same port locally (Vercel serves frontend/dist via CDN)
if not settings.is_vercel and settings.frontend_dist_dir.exists():
    assets_dir = settings.frontend_dist_dir / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str):
        if full_path == "api" or full_path.startswith(("api/", "docs", "redoc", "openapi.json")):
            raise HTTPException(status_code=404, detail="Not Found")

        candidate = (settings.frontend_dist_dir / full_path).resolve()
        dist_root = settings.frontend_dist_dir.resolve()
        if full_path and candidate.is_file() and str(candidate).startswith(str(dist_root)):
            return FileResponse(candidate)

        index_file = settings.frontend_dist_dir / "index.html"
        if index_file.exists():
            return FileResponse(index_file)
        raise HTTPException(status_code=404, detail="Frontend build not found. Run 'npm run build'.")
