"""DB layer tests. Uses in-memory SQLite — no external dependencies needed."""
from __future__ import annotations

from datetime import date, datetime, timezone

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.models import Base, OrderRow, QCLogRow
from app.db.queries import (
    fetch_daily_stats,
    insert_agent_run,
    insert_order,
    insert_qc_log,
    list_orders,
    list_qc_logs,
)
from app.models.schemas import DefectFinding, OrderInfo, QCResult


@pytest.fixture
async def session():
    """Fresh in-memory SQLite session for each test."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    SessionLocal = async_sessionmaker(engine, expire_on_commit=False)
    async with SessionLocal() as s:
        yield s

    await engine.dispose()


# ============================================================
# Order tests
# ============================================================


@pytest.mark.asyncio
async def test_insert_and_list_orders(session):
    order = OrderInfo(
        customer_name="Test User",
        customer_email="test@example.com",
        model="Air Max 90",
        size=42,
        quantity=2,
        deadline=date(2026, 6, 1),
        confidence=0.95,
        missing_fields=[],
    )
    row = await insert_order(session, order, raw_input="test email")
    await session.commit()

    assert row.id is not None
    assert row.model == "Air Max 90"
    assert row.status == "pending"

    rows = await list_orders(session)
    assert len(rows) == 1
    assert rows[0].customer_name == "Test User"


@pytest.mark.asyncio
async def test_list_orders_status_filter(session):
    o1 = OrderInfo(model="A", quantity=1, missing_fields=[], confidence=1.0)
    o2 = OrderInfo(model="B", quantity=1, missing_fields=[], confidence=1.0)
    r1 = await insert_order(session, o1)
    r2 = await insert_order(session, o2)
    r2.status = "shipped"
    await session.commit()

    pending = await list_orders(session, status="pending")
    shipped = await list_orders(session, status="shipped")
    assert len(pending) == 1 and pending[0].id == r1.id
    assert len(shipped) == 1 and shipped[0].id == r2.id


# ============================================================
# QC log tests
# ============================================================


@pytest.mark.asyncio
async def test_insert_qc_log_with_findings(session):
    qc = QCResult(
        is_defective=True,
        findings=[
            DefectFinding(
                defect_type="scratch",
                location="upper toe",
                severity="medium",
                confidence=0.87,
                description="visible scratch",
            )
        ],
        overall_severity="medium",
        recommendation="rework",
        raw_description="One scratch found",
        model_used="gemini-2.5-flash",
        inference_ms=1234,
    )
    row = await insert_qc_log(session, qc, image_path="/tmp/test.jpg")
    await session.commit()

    assert row.id is not None
    assert row.is_defective is True
    assert row.findings[0]["defect_type"] == "scratch"

    rows = await list_qc_logs(session, is_defective=True)
    assert len(rows) == 1


# ============================================================
# Daily stats aggregation (the Report Agent's data source)
# ============================================================


@pytest.mark.asyncio
async def test_fetch_daily_stats_empty(session):
    stats = await fetch_daily_stats(session, date.today())
    assert stats["total_orders"] == 0
    assert stats["total_qc_runs"] == 0
    assert stats["defective_count"] == 0
    assert stats["top_defects"] == []


@pytest.mark.asyncio
async def test_fetch_daily_stats_with_data(session):
    """Insert orders + QC logs, verify aggregation."""
    today = datetime.now(timezone.utc).date()

    # 3 orders today
    for i in range(3):
        order = OrderInfo(model=f"Shoe-{i}", quantity=1, missing_fields=[], confidence=1.0)
        await insert_order(session, order)

    # 2 QC logs: 1 defective with scratch, 1 pass
    bad_qc = QCResult(
        is_defective=True,
        findings=[
            DefectFinding(
                defect_type="scratch",
                location="heel",
                severity="medium",
                confidence=0.9,
                description="x",
            )
        ],
        recommendation="rework",
        overall_severity="medium",
        raw_description="x",
        model_used="gemini-2.5-flash",
        inference_ms=1000,
    )
    good_qc = QCResult(
        is_defective=False,
        findings=[],
        recommendation="pass",
        raw_description="ok",
        model_used="gemini-2.5-flash",
        inference_ms=1000,
    )
    await insert_qc_log(session, bad_qc, image_path="/a.jpg")
    await insert_qc_log(session, good_qc, image_path="/b.jpg")
    await session.commit()

    stats = await fetch_daily_stats(session, today)
    assert stats["total_orders"] == 3
    assert stats["total_qc_runs"] == 2
    assert stats["defective_count"] == 1
    assert stats["pending_orders"] == 3  # all default to pending
    assert {"defect_type": "scratch", "count": 1} in stats["top_defects"]


# ============================================================
# Agent run logs
# ============================================================


@pytest.mark.asyncio
async def test_insert_agent_run_computes_total_latency(session):
    trace = [
        {"node": "router", "latency_ms": 10},
        {"node": "qc", "latency_ms": 1500},
        {"node": "format_output", "latency_ms": 5},
    ]
    row = await insert_agent_run(
        session,
        input_type="qc",
        success=True,
        trace=trace,
    )
    await session.commit()

    assert row.total_latency_ms == 1515
    assert row.success is True
    assert row.input_type == "qc"
