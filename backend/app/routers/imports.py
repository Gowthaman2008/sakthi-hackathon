"""CSV/XLSX import preview, commit, error download, and history endpoints."""
import json
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import ImportJob, Workspace
from ..services.import_service import commit_import, generate_error_csv, parse_uploaded_file, preview_import

router = APIRouter(prefix="/api/imports", tags=["imports"])


@router.get("")
def list_imports(workspace_id: int = Query(...), db: Session = Depends(get_db)):
    ws = db.get(Workspace, workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found.")
    jobs = list(
        db.scalars(
            select(ImportJob).where(ImportJob.workspace_id == workspace_id).order_by(ImportJob.id.desc()).limit(50)
        ).all()
    )
    return [
        {
            "id": j.id,
            "filename": j.filename,
            "status": j.status,
            "counts": j.counts_json,
            "created_at": j.created_at.isoformat(),
        }
        for j in jobs
    ]


@router.post("/preview")
async def import_preview(
    workspace_id: int = Form(...),
    dataset_type: str = Form(...),
    column_mapping: str | None = Form(None),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    ws = db.get(Workspace, workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found.")

    content = await file.read()
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(status_code=400, detail=f"File exceeds max upload size ({settings.max_upload_mb} MB).")

    try:
        mapping_dict = json.loads(column_mapping) if column_mapping else {}
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid column_mapping JSON.")

    try:
        headers, rows = parse_uploaded_file(file.filename or "upload.csv", content, max_rows=settings.max_import_rows)
        job = preview_import(db, workspace_id, file.filename or "upload.csv", dataset_type, headers, rows, mapping_dict)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    return {
        "import_id": job.id,
        "filename": job.filename,
        "status": job.status,
        "headers": headers,
        "counts": job.counts_json,
        "errors_preview": job.error_rows_json[:25],
    }


@router.post("/{import_id}/commit")
def import_commit(import_id: int, db: Session = Depends(get_db)):
    job = db.get(ImportJob, import_id)
    if not job:
        raise HTTPException(status_code=404, detail="Import job not found.")
    try:
        committed = commit_import(db, job)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return {
        "import_id": committed.id,
        "status": committed.status,
        "counts": committed.counts_json,
    }


@router.get("/{import_id}/errors")
def import_errors(import_id: int, db: Session = Depends(get_db)):
    job = db.get(ImportJob, import_id)
    if not job:
        raise HTTPException(status_code=404, detail="Import job not found.")
    csv_text = generate_error_csv(job)
    return PlainTextResponse(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="import_{import_id}_errors.csv"'},
    )
