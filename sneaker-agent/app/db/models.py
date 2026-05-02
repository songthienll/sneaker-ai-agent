"""
Database models — SQLAlchemy 2.0 async style.

Three tables:
- orders: extracted by Order Agent
- qc_logs: produced by QC Agent
- agent_runs: every graph invocation (observability)

Design principles:
- All tables have id (PK), created_at (audit) — uniform interface
- JSON columns for flexible data (findings, missing_fields) instead of joined tables
  → trade-off: slightly less queryable but much simpler for MVP
- Indexes on commonly-queried fields (created_at, defect_type, status)
- Designed for SQLite in dev → PostgreSQL in prod (no SQLite-specific types)
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import JSON, Date, DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Base for all SQLAlchemy models."""


# ============================================================
# Orders
# ============================================================


class OrderRow(Base):
    """Persisted output of Order Agent."""

    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )

    # Extracted fields — most are nullable because extraction may be partial
    customer_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    customer_email: Mapped[str | None] = mapped_column(String(200), nullable=True, index=True)
    model: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    color: Mapped[str | None] = mapped_column(String(50), nullable=True)
    size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quantity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    deadline: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    special_notes: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    # Extraction metadata
    confidence: Mapped[float] = mapped_column(Float, default=1.0)
    missing_fields: Mapped[list[str]] = mapped_column(JSON, default=list)

    # Lifecycle
    status: Mapped[str] = mapped_column(
        String(20), default="pending", index=True
    )  # pending | confirmed | shipped | cancelled

    # Audit
    raw_input: Mapped[str | None] = mapped_column(String(5000), nullable=True)

    def __repr__(self) -> str:
        return f"<Order id={self.id} model={self.model!r} qty={self.quantity} status={self.status}>"


# ============================================================
# QC Logs
# ============================================================


class QCLogRow(Base):
    """Persisted output of QC Agent — one row per analyzed image."""

    __tablename__ = "qc_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )

    image_path: Mapped[str] = mapped_column(String(500))
    is_defective: Mapped[bool] = mapped_column(default=False, index=True)
    overall_severity: Mapped[str | None] = mapped_column(
        String(20), nullable=True, index=True
    )  # low | medium | high | critical
    recommendation: Mapped[str] = mapped_column(
        String(20), index=True
    )  # pass | rework | reject

    # findings is a list of {defect_type, location, severity, confidence, description}
    findings: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    raw_description: Mapped[str] = mapped_column(String(2000), default="")

    # Performance metadata
    model_used: Mapped[str] = mapped_column(String(100))
    inference_ms: Mapped[int] = mapped_column(Integer, default=0)

    # Optional link to an order being QC'd
    order_id: Mapped[int | None] = mapped_column(
        ForeignKey("orders.id"), nullable=True, index=True
    )
    order: Mapped[OrderRow | None] = relationship("OrderRow", lazy="selectin")

    def __repr__(self) -> str:
        return (
            f"<QCLog id={self.id} defective={self.is_defective} "
            f"recommendation={self.recommendation}>"
        )


# ============================================================
# Agent Runs (observability)
# ============================================================


class AgentRunRow(Base):
    """One row per graph invocation. Used for analytics and debugging.

    This table is what makes the project look professional in interviews —
    you can show traces, latency distributions, model usage stats, error rates.
    """

    __tablename__ = "agent_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )

    input_type: Mapped[str] = mapped_column(String(20), index=True)  # qc | order | report
    success: Mapped[bool] = mapped_column(default=True, index=True)
    error: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    error_node: Mapped[str | None] = mapped_column(String(50), nullable=True)

    # Full trace as JSON: list of {node, model, latency_ms, ...}
    trace: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    total_latency_ms: Mapped[int] = mapped_column(Integer, default=0, index=True)

    def __repr__(self) -> str:
        return (
            f"<AgentRun id={self.id} type={self.input_type} "
            f"success={self.success} latency={self.total_latency_ms}ms>"
        )


def utcnow() -> datetime:
    """Helper: timezone-aware UTC now."""
    return datetime.now(timezone.utc)
