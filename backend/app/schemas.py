"""Pydantic v2 request and response schemas for ZeroDefect AI."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator


VALID_CATEGORIES = [
    "Quality deviation",
    "Physical defect",
    "Packaging",
    "Contamination / foreign matter",
    "Infestation",
    "Sensory characteristics",
    "Weight / quantity",
    "Process defect",
    "Customer-specific concern",
]

VALID_SEVERITIES = ["Low", "Medium", "High"]
VALID_EFFECTIVENESS = ["Effective", "Ineffective", "Pending"]


class WorkspaceOut(BaseModel):
    id: int
    name: str
    data_origin: str
    created_at: datetime


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    data_origin: Literal["SYNTHETIC", "REAL"] = "REAL"


class BatchPreDispatchFeatures(BaseModel):
    """Strictly the 12 pre-dispatch features — no outcome or future fields."""
    product_id: str = Field(min_length=1, max_length=64)
    customer_id: str = Field(min_length=1, max_length=64)
    line_id: str = Field(min_length=1, max_length=32)
    supplier_id: str = Field(min_length=1, max_length=32)
    shift: Literal["A", "B", "C"]
    units_dispatched: int = Field(gt=0, le=1_000_000)
    temp_deviation_z: float = Field(ge=-20.0, le=20.0)
    moisture_deviation_z: float = Field(ge=-20.0, le=20.0)
    weight_deviation_pct: float = Field(ge=0.0, le=100.0)
    seal_defect_pct: float = Field(ge=0.0, le=100.0)
    storage_days: int = Field(ge=0, le=3650)
    test_result: Literal["PASS", "REVIEW"]


class PredictionRequest(BaseModel):
    workspace_id: int
    batch_id: int | None = None
    features: BatchPreDispatchFeatures
    create_alert_if_elevated: bool = True


class PredictionCompareRequest(BaseModel):
    workspace_id: int
    baseline: BatchPreDispatchFeatures
    scenario: BatchPreDispatchFeatures


class ComplaintCreate(BaseModel):
    workspace_id: int
    external_complaint_id: str | None = None
    batch_external_id: str | None = None
    complaint_date: date
    customer_code: str = Field(min_length=1, max_length=64)
    product_code: str = Field(min_length=1, max_length=64)
    category: str
    complaint_text: str = Field(min_length=3, max_length=4000)
    severity: Literal["Low", "Medium", "High"] = "Medium"
    suspected_root_cause: str = Field(default="Under investigation", max_length=256)
    root_cause_verified: bool = False
    corrective_action: str = Field(default="", max_length=2000)
    action_effectiveness: Literal["Effective", "Ineffective", "Pending"] = "Pending"
    closed_date: date | None = None

    @field_validator("category")
    @classmethod
    def check_category(cls, v: str) -> str:
        if v not in VALID_CATEGORIES:
            raise ValueError(f"Invalid category. Must be one of: {VALID_CATEGORIES}")
        return v


class ComplaintPatch(BaseModel):
    category: str | None = None
    severity: Literal["Low", "Medium", "High"] | None = None
    suspected_root_cause: str | None = None
    root_cause_verified: bool | None = None
    corrective_action: str | None = None
    action_effectiveness: Literal["Effective", "Ineffective", "Pending"] | None = None
    closed_date: date | None = None

    @field_validator("category")
    @classmethod
    def check_category(cls, v: str | None) -> str | None:
        if v is not None and v not in VALID_CATEGORIES:
            raise ValueError(f"Invalid category. Must be one of: {VALID_CATEGORIES}")
        return v


class ClassifyRequest(BaseModel):
    workspace_id: int
    complaint_text: str = Field(min_length=3, max_length=4000)


class BatchCreate(BaseModel):
    workspace_id: int
    external_batch_id: str = Field(min_length=1, max_length=64)
    product_code: str = Field(min_length=1, max_length=64)
    customer_code: str = Field(min_length=1, max_length=64)
    line_id: str = Field(min_length=1, max_length=32)
    supplier_id: str = Field(min_length=1, max_length=32)
    shift: Literal["A", "B", "C"]
    dispatch_date: date | None = None
    units_dispatched: int = Field(gt=0)
    temp_deviation_z: float
    moisture_deviation_z: float
    weight_deviation_pct: float = Field(ge=0.0)
    seal_defect_pct: float = Field(ge=0.0)
    storage_days: int = Field(ge=0)
    test_result: Literal["PASS", "REVIEW"]


class BatchPatch(BaseModel):
    dispatch_date: date | None = None
    temp_deviation_z: float | None = Field(default=None, ge=-20.0, le=20.0)
    moisture_deviation_z: float | None = Field(default=None, ge=-20.0, le=20.0)
    weight_deviation_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    seal_defect_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    storage_days: int | None = Field(default=None, ge=0, le=3650)
    test_result: Literal["PASS", "REVIEW"] | None = None
    qa_reviewer: str | None = Field(default=None, max_length=120)


class AlertPatch(BaseModel):
    state: Literal["open", "acknowledged", "resolved"]
    acknowledged_by: str | None = None


class ActionCreate(BaseModel):
    workspace_id: int
    alert_id: int | None = None
    complaint_id: int | None = None
    owner: str = Field(min_length=1, max_length=120)
    due_date: date | None = None
    type: str = Field(default="Preventive QA Check", max_length=64)
    recommendation: str = Field(min_length=3, max_length=2000)
    evidence_json: dict[str, Any] = Field(default_factory=dict)
    notes: str = ""


class ActionPatch(BaseModel):
    status: Literal["pending", "qa_approved", "in_progress", "completed", "rejected"] | None = None
    qa_decision: Literal["approved", "rejected"] | None = None
    owner: str | None = None
    due_date: date | None = None
    notes: str | None = None


class ActionEffectivenessReview(BaseModel):
    effectiveness: Literal["Effective", "Ineffective"]
    notes: str = Field(default="", max_length=2000)
    actor: str = Field(default="qa_manager", max_length=120)


class TrainModelRequest(BaseModel):
    workspace_id: int
    train_end: str = "2022-01-01"
    val_end: str = "2024-01-01"
    activate: bool = True
