"""
Seed script — populate DB with realistic demo data.

Run: python -m app.db.seed

Generates:
- 25 orders spread over the last 7 days, mix of statuses
- 60 QC logs spread over the last 7 days, ~30% defective
- A few orders linked to QC logs (realistic shop floor flow)

This makes the Report Agent produce meaningful output even before any
real agent runs happen — useful for demo videos and screenshots.
"""
from __future__ import annotations

import asyncio
import random
from datetime import datetime, timedelta, timezone

from loguru import logger

from app.db.models import AgentRunRow, OrderRow, QCLogRow
from app.db.session import get_session, init_db


# ---- Sample data pools ----

SHOE_MODELS = [
    "Air Max 90", "Stan Smith", "Chuck Taylor", "Air Force 1",
    "Ultraboost 22", "Old Skool", "Gel-Lyte III", "Yeezy 350",
    "Jordan 1 Mid", "Samba OG",
]
COLORS = ["white", "black", "navy", "red", "grey", "olive", "cream", "beige"]
CUSTOMERS = [
    ("Nguyen Van A", "vana@example.com"),
    ("Tran Thi B", "thib@example.com"),
    ("Le Hoang C", "hoangc@example.com"),
    ("Pham Minh D", "minhd@example.com"),
    ("Hoang Lan E", "lane@example.com"),
    ("John Smith", "john.smith@gmail.com"),
    ("Emily Chen", "emily.chen@outlook.com"),
    ("Maria Garcia", "maria.g@yahoo.com"),
]
STATUSES = ["pending", "pending", "pending", "confirmed", "confirmed", "shipped"]

DEFECT_TYPES = [
    "scratch", "stitching_defect", "sole_damage",
    "color_mismatch", "glue_residue", "deformation", "dirty",
]
LOCATIONS = [
    "upper toe area", "left heel", "right heel", "sole edge near midsole",
    "tongue", "lateral side", "medial side", "back collar", "outsole tread",
]
SEVERITIES = ["low", "low", "medium", "medium", "high", "critical"]
RECOMMENDATIONS_BY_SEVERITY = {
    "low": "pass",
    "medium": "rework",
    "high": "reject",
    "critical": "reject",
}


def _random_datetime_in_last_n_days(n: int) -> datetime:
    """Random UTC datetime in the last n days."""
    now = datetime.now(timezone.utc)
    delta_seconds = random.randint(0, n * 86400)
    return now - timedelta(seconds=delta_seconds)


def _random_finding() -> dict:
    severity = random.choice(SEVERITIES)
    defect_type = random.choice(DEFECT_TYPES)
    return {
        "defect_type": defect_type,
        "location": random.choice(LOCATIONS),
        "severity": severity,
        "confidence": round(random.uniform(0.6, 0.98), 2),
        "description": f"Visible {defect_type.replace('_', ' ')} on {random.choice(LOCATIONS)}",
    }


# ---- Generators ----


def _make_order_row(days_back: int = 7) -> OrderRow:
    name, email = random.choice(CUSTOMERS)
    return OrderRow(
        created_at=_random_datetime_in_last_n_days(days_back),
        customer_name=name,
        customer_email=email,
        model=random.choice(SHOE_MODELS),
        color=random.choice(COLORS),
        size=random.choice([38, 39, 40, 41, 42, 43, 44]),
        quantity=random.randint(1, 5),
        deadline=(datetime.now(timezone.utc).date() + timedelta(days=random.randint(3, 30))),
        special_notes=random.choice([None, None, "Gift wrap please", "Urgent delivery"]),
        confidence=round(random.uniform(0.7, 1.0), 2),
        missing_fields=[],
        status=random.choice(STATUSES),
        raw_input=None,
    )


def _make_qc_log_row(days_back: int = 7) -> QCLogRow:
    is_defective = random.random() < 0.3  # 30% defect rate

    if is_defective:
        n_findings = random.randint(1, 3)
        findings = [_random_finding() for _ in range(n_findings)]
        # overall = highest severity
        sev_order = ["low", "medium", "high", "critical"]
        overall = max(findings, key=lambda f: sev_order.index(f["severity"]))["severity"]
        recommendation = RECOMMENDATIONS_BY_SEVERITY[overall]
        raw_desc = (
            f"Found {len(findings)} defect(s). Most severe: "
            f"{findings[0]['defect_type']} ({overall} severity)."
        )
    else:
        findings = []
        overall = None
        recommendation = "pass"
        raw_desc = "No visible defects. Sneaker meets quality standards."

    return QCLogRow(
        created_at=_random_datetime_in_last_n_days(days_back),
        image_path=f"data/qc_samples/sample_{random.randint(1, 100):03d}.jpg",
        is_defective=is_defective,
        overall_severity=overall,
        recommendation=recommendation,
        findings=findings,
        raw_description=raw_desc,
        model_used="gemini-2.5-flash",
        inference_ms=random.randint(800, 2500),
        order_id=None,
    )


def _make_agent_run_row() -> AgentRunRow:
    input_type = random.choice(["qc", "order", "report", "qc", "order"])  # qc/order more common
    success = random.random() > 0.05  # 5% failure rate
    trace_len = random.randint(2, 4)
    trace = [
        {"node": "router", "method": "rule", "latency_ms": random.randint(0, 5)},
        {
            "node": input_type,
            "model": "gemini-2.5-flash" if input_type == "qc" else "llama-3.3-70b-versatile",
            "latency_ms": random.randint(400, 2000),
        },
        {"node": "format_output", "latency_ms": random.randint(0, 5)},
    ][:trace_len]
    return AgentRunRow(
        created_at=_random_datetime_in_last_n_days(7),
        input_type=input_type,
        success=success,
        error=None if success else "Sample timeout error",
        error_node=None if success else input_type,
        trace=trace,
        total_latency_ms=sum(t["latency_ms"] for t in trace),
    )


# ---- Main seed function ----


async def seed(
    n_orders: int = 25,
    n_qc_logs: int = 60,
    n_agent_runs: int = 80,
    reset: bool = False,
) -> None:
    """Populate DB with realistic demo data."""
    await init_db()

    if reset:
        from app.db.session import drop_all
        await drop_all()
        await init_db()
        logger.info("Reset and re-initialized DB")

    async with get_session() as session:
        # Orders
        orders = [_make_order_row() for _ in range(n_orders)]
        session.add_all(orders)
        await session.flush()

        # QC logs (some linked to orders)
        qc_logs = [_make_qc_log_row() for _ in range(n_qc_logs)]
        # Link about 30% of QC logs to random orders
        for log in qc_logs:
            if random.random() < 0.3 and orders:
                log.order_id = random.choice(orders).id
        session.add_all(qc_logs)

        # Agent runs (pure observability)
        runs = [_make_agent_run_row() for _ in range(n_agent_runs)]
        session.add_all(runs)

        # Commit happens on context exit

    logger.info(
        f"Seeded {n_orders} orders, {n_qc_logs} QC logs, {n_agent_runs} agent runs"
    )


if __name__ == "__main__":
    import sys

    reset_flag = "--reset" in sys.argv
    asyncio.run(seed(reset=reset_flag))
