"""
CRUD functions for orders, qc_logs, agent_runs.

Each function:
- Takes an open AsyncSession (caller manages transaction)
- Returns SQLAlchemy ORM objects or plain dicts

Design: keep raw SQLAlchemy here, return Pydantic models in the API layer.
This separation makes the DB logic testable without spinning up FastAPI.
"""
from __future__ import annotations

from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AgentRunRow, OrderRow, QCLogRow
from app.models.schemas import OrderInfo, QCResult


# ============================================================
# Orders
# ============================================================


async def insert_order(
    session: AsyncSession,
    order: OrderInfo,
    raw_input: str | None = None,
) -> OrderRow:
    """Persist an OrderInfo → OrderRow."""
    row = OrderRow(
        customer_name=order.customer_name,
        customer_email=order.customer_email,
        model=order.model,
        color=order.color,
        size=order.size,
        quantity=order.quantity,
        deadline=order.deadline,
        special_notes=order.special_notes,
        confidence=order.confidence,
        missing_fields=order.missing_fields,
        raw_input=raw_input,
        status="pending",
    )
    session.add(row)
    await session.flush()  # populate row.id
    return row


async def get_order(session: AsyncSession, order_id: int) -> OrderRow | None:
    return await session.get(OrderRow, order_id)


async def list_orders(
    session: AsyncSession,
    status: str | None = None,
    limit: int = 50,
) -> list[OrderRow]:
    stmt = select(OrderRow).order_by(OrderRow.created_at.desc()).limit(limit)
    if status:
        stmt = stmt.where(OrderRow.status == status)
    result = await session.execute(stmt)
    return list(result.scalars().all())


# ============================================================
# QC Logs
# ============================================================


async def insert_qc_log(
    session: AsyncSession,
    qc_result: QCResult,
    image_path: str,
    order_id: int | None = None,
) -> QCLogRow:
    """Persist a QCResult → QCLogRow."""
    row = QCLogRow(
        image_path=image_path,
        is_defective=qc_result.is_defective,
        overall_severity=qc_result.overall_severity,
        recommendation=qc_result.recommendation,
        findings=[f.model_dump() for f in qc_result.findings],
        raw_description=qc_result.raw_description,
        model_used=qc_result.model_used,
        inference_ms=qc_result.inference_ms,
        order_id=order_id,
    )
    session.add(row)
    await session.flush()
    return row


async def list_qc_logs(
    session: AsyncSession,
    is_defective: bool | None = None,
    limit: int = 50,
) -> list[QCLogRow]:
    stmt = select(QCLogRow).order_by(QCLogRow.created_at.desc()).limit(limit)
    if is_defective is not None:
        stmt = stmt.where(QCLogRow.is_defective == is_defective)
    result = await session.execute(stmt)
    return list(result.scalars().all())


# ============================================================
# Agent Runs
# ============================================================


async def insert_agent_run(
    session: AsyncSession,
    *,
    input_type: str,
    success: bool,
    trace: list[dict[str, Any]],
    error: str | None = None,
    error_node: str | None = None,
) -> AgentRunRow:
    """Log a graph invocation for observability."""
    total_ms = sum(int(t.get("latency_ms", 0)) for t in trace)
    row = AgentRunRow(
        input_type=input_type,
        success=success,
        error=error,
        error_node=error_node,
        trace=trace,
        total_latency_ms=total_ms,
    )
    session.add(row)
    await session.flush()
    return row


# ============================================================
# Report aggregation (this is what Report Agent calls)
# ============================================================


def _utc_day_bounds(target_date: date) -> tuple[datetime, datetime]:
    """Return (start, end) UTC datetimes covering one full day."""
    start = datetime.combine(target_date, time.min, tzinfo=timezone.utc)
    end = start + timedelta(days=1)
    return start, end


async def fetch_daily_stats(session: AsyncSession, target_date: date) -> dict[str, Any]:
    """Aggregate stats for a single day. Used by Report Agent.

    Returns a dict matching the shape Report Agent expects:
        {
            "date": date,
            "total_orders": int,
            "total_qc_runs": int,
            "defective_count": int,
            "top_defects": [{"defect_type": str, "count": int}, ...],
            "pending_orders": int,
        }
    """
    start, end = _utc_day_bounds(target_date)

    # --- orders today ---
    total_orders_stmt = select(func.count(OrderRow.id)).where(
        OrderRow.created_at >= start, OrderRow.created_at < end
    )
    total_orders = (await session.execute(total_orders_stmt)).scalar_one() or 0

    # --- pending orders (across all dates, not just today) ---
    pending_orders_stmt = select(func.count(OrderRow.id)).where(OrderRow.status == "pending")
    pending_orders = (await session.execute(pending_orders_stmt)).scalar_one() or 0

    # --- QC runs today ---
    total_qc_stmt = select(func.count(QCLogRow.id)).where(
        QCLogRow.created_at >= start, QCLogRow.created_at < end
    )
    total_qc_runs = (await session.execute(total_qc_stmt)).scalar_one() or 0

    defective_stmt = select(func.count(QCLogRow.id)).where(
        QCLogRow.created_at >= start,
        QCLogRow.created_at < end,
        QCLogRow.is_defective.is_(True),
    )
    defective_count = (await session.execute(defective_stmt)).scalar_one() or 0

    # --- top defect types today ---
    qc_logs_stmt = select(QCLogRow.findings).where(
        QCLogRow.created_at >= start,
        QCLogRow.created_at < end,
        QCLogRow.is_defective.is_(True),
    )
    findings_lists = (await session.execute(qc_logs_stmt)).scalars().all()

    defect_counter: Counter[str] = Counter()
    for findings in findings_lists:
        for f in findings or []:
            dtype = f.get("defect_type")
            if dtype and dtype != "no_defect":
                defect_counter[dtype] += 1

    top_defects = [
        {"defect_type": dtype, "count": count}
        for dtype, count in defect_counter.most_common(5)
    ]

    return {
        "date": target_date,
        "total_orders": int(total_orders),
        "total_qc_runs": int(total_qc_runs),
        "defective_count": int(defective_count),
        "top_defects": top_defects,
        "pending_orders": int(pending_orders),
    }
