"""SQLAlchemy 2.0 ORM models for ZeroDefect AI."""
from datetime import datetime, date, timezone
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    JSON,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Workspace(Base):
    __tablename__ = "workspaces"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    data_origin: Mapped[str] = mapped_column(
        String(32), nullable=False, default="SYNTHETIC"
    )  # SYNTHETIC | REAL
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        CheckConstraint("data_origin IN ('SYNTHETIC', 'REAL')", name="ck_workspace_origin"),
    )


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)

    __table_args__ = (
        UniqueConstraint("workspace_id", "code", name="uq_product_ws_code"),
        Index("ix_products_ws", "workspace_id"),
    )


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    pseudonymous_code: Mapped[str] = mapped_column(String(64), nullable=False)

    __table_args__ = (
        UniqueConstraint("workspace_id", "pseudonymous_code", name="uq_customer_ws_code"),
        Index("ix_customers_ws", "workspace_id"),
    )


class Batch(Base):
    __tablename__ = "batches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    external_batch_id: Mapped[str] = mapped_column(String(64), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="RESTRICT"), nullable=False)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False)
    line_id: Mapped[str] = mapped_column(String(32), nullable=False)
    supplier_id: Mapped[str] = mapped_column(String(32), nullable=False)
    shift: Mapped[str] = mapped_column(String(16), nullable=False)
    dispatch_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    units_dispatched: Mapped[int] = mapped_column(Integer, nullable=False)
    temp_deviation_z: Mapped[float] = mapped_column(Float, nullable=False)
    moisture_deviation_z: Mapped[float] = mapped_column(Float, nullable=False)
    weight_deviation_pct: Mapped[float] = mapped_column(Float, nullable=False)
    seal_defect_pct: Mapped[float] = mapped_column(Float, nullable=False)
    storage_days: Mapped[int] = mapped_column(Integer, nullable=False)
    test_result: Mapped[str] = mapped_column(String(32), nullable=False)
    observation_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    complaint_within_30d: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    product: Mapped[Product] = relationship("Product")
    customer: Mapped[Customer] = relationship("Customer")

    __table_args__ = (
        UniqueConstraint("workspace_id", "external_batch_id", name="uq_batch_ws_ext"),
        CheckConstraint("units_dispatched > 0", name="ck_batch_units_pos"),
        CheckConstraint("weight_deviation_pct >= 0", name="ck_batch_weight_nonneg"),
        CheckConstraint("seal_defect_pct >= 0", name="ck_batch_seal_nonneg"),
        CheckConstraint("storage_days >= 0", name="ck_batch_storage_nonneg"),
        CheckConstraint("complaint_within_30d IS NULL OR complaint_within_30d IN (0, 1)", name="ck_batch_target"),
        Index("ix_batches_ws_dispatch", "workspace_id", "dispatch_date"),
        Index("ix_batches_ws_product", "workspace_id", "product_id"),
        Index("ix_batches_ws_line", "workspace_id", "line_id"),
    )


class Complaint(Base):
    __tablename__ = "complaints"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    external_complaint_id: Mapped[str] = mapped_column(String(64), nullable=False)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("batches.id", ondelete="SET NULL"), nullable=True)
    complaint_date: Mapped[date] = mapped_column(Date, nullable=False)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="RESTRICT"), nullable=False)
    category: Mapped[str] = mapped_column(String(120), nullable=False)
    complaint_text: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False)
    suspected_root_cause: Mapped[str] = mapped_column(String(256), nullable=False, default="Under investigation")
    root_cause_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    corrective_action: Mapped[str] = mapped_column(Text, nullable=False, default="")
    action_effectiveness: Mapped[str] = mapped_column(String(32), nullable=False, default="Pending")
    closed_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    batch: Mapped[Batch | None] = relationship("Batch")
    product: Mapped[Product] = relationship("Product")
    customer: Mapped[Customer] = relationship("Customer")

    __table_args__ = (
        UniqueConstraint("workspace_id", "external_complaint_id", name="uq_complaint_ws_ext"),
        CheckConstraint("severity IN ('Low', 'Medium', 'High')", name="ck_complaint_severity"),
        CheckConstraint("action_effectiveness IN ('Effective', 'Ineffective', 'Pending')", name="ck_complaint_eff"),
        Index("ix_complaints_ws_date", "workspace_id", "complaint_date"),
        Index("ix_complaints_ws_cat", "workspace_id", "category"),
        Index("ix_complaints_ws_prod", "workspace_id", "product_id"),
    )


class ModelRun(Base):
    __tablename__ = "model_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    algorithm: Mapped[str] = mapped_column(String(120), nullable=False)
    trained_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    feature_schema_version: Mapped[str] = mapped_column(String(32), nullable=False, default="v1")
    data_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    train_window: Mapped[str] = mapped_column(String(128), nullable=False)
    validation_window: Mapped[str] = mapped_column(String(128), nullable=False)
    test_window: Mapped[str] = mapped_column(String(128), nullable=False)
    metrics_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    threshold: Mapped[float] = mapped_column(Float, nullable=False)
    artifact_path: Mapped[str] = mapped_column(String(256), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")

    __table_args__ = (
        CheckConstraint("status IN ('active', 'archived', 'failed')", name="ck_model_run_status"),
        Index("ix_model_runs_ws_status", "workspace_id", "status"),
    )


class Prediction(Base):
    __tablename__ = "predictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("batches.id", ondelete="SET NULL"), nullable=True)
    model_run_id: Mapped[int] = mapped_column(ForeignKey("model_runs.id", ondelete="RESTRICT"), nullable=False)
    scored_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    feature_snapshot_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    probability: Mapped[float] = mapped_column(Float, nullable=False)
    conditional_categories_json: Mapped[list] = mapped_column(JSON, nullable=False)
    contributions_json: Mapped[list] = mapped_column(JSON, nullable=False)
    risk_band: Mapped[str] = mapped_column(String(32), nullable=False)
    data_origin: Mapped[str] = mapped_column(String(32), nullable=False, default="SYNTHETIC")

    __table_args__ = (
        Index("ix_predictions_ws_scored", "workspace_id", "scored_at"),
    )


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    prediction_id: Mapped[int | None] = mapped_column(ForeignKey("predictions.id", ondelete="SET NULL"), nullable=True)
    type: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="open")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acknowledged_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        CheckConstraint("state IN ('open', 'acknowledged', 'resolved')", name="ck_alert_state"),
        Index("ix_alerts_ws_state", "workspace_id", "state"),
        UniqueConstraint("workspace_id", "prediction_id", "type", name="uq_alert_ws_pred_type"),
    )


class Action(Base):
    __tablename__ = "actions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    alert_id: Mapped[int | None] = mapped_column(ForeignKey("alerts.id", ondelete="SET NULL"), nullable=True)
    complaint_id: Mapped[int | None] = mapped_column(ForeignKey("complaints.id", ondelete="SET NULL"), nullable=True)
    owner: Mapped[str] = mapped_column(String(120), nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    type: Mapped[str] = mapped_column(String(64), nullable=False, default="Preventive QA Check")
    recommendation: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    qa_decision: Mapped[str | None] = mapped_column(String(32), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    effectiveness: Mapped[str | None] = mapped_column(String(32), nullable=True)
    effectiveness_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'qa_approved', 'in_progress', 'completed', 'effectiveness_reviewed', 'rejected')",
            name="ck_action_status",
        ),
        Index("ix_actions_ws_status", "workspace_id", "status"),
    )


class ImportJob(Base):
    __tablename__ = "imports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    filename: Mapped[str] = mapped_column(String(256), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="preview")
    counts_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    error_rows_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    payload_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        Index("ix_imports_ws", "workspace_id"),
    )


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    actor: Mapped[str] = mapped_column(String(120), nullable=False, default="qa_demo_user")
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False)
    details_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        Index("ix_audit_ws_created", "workspace_id", "created_at"),
    )
