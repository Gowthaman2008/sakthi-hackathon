"""Workspace management endpoints."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Workspace
from ..schemas import WorkspaceCreate, WorkspaceOut

router = APIRouter(prefix="/api/workspaces", tags=["workspaces"])


@router.get("", response_model=list[WorkspaceOut])
def list_workspaces(db: Session = Depends(get_db)):
    return list(db.scalars(select(Workspace).order_by(Workspace.id)).all())


@router.post("", response_model=WorkspaceOut, status_code=201)
def create_workspace(payload: WorkspaceCreate, db: Session = Depends(get_db)):
    existing = db.scalar(select(Workspace).where(Workspace.name == payload.name))
    if existing:
        raise HTTPException(status_code=409, detail="Workspace with this name already exists.")
    ws = Workspace(name=payload.name, data_origin=payload.data_origin)
    db.add(ws)
    db.commit()
    db.refresh(ws)
    return ws
