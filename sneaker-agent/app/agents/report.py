"""
Report Agent — aggregates DB data into a daily Markdown report.

Provider: Groq (Llama 3.3 70B Versatile)
Why: Same model as Order — reuses provider client (cache hit on `get_llm`).
The summary task is text-only and benefits from Groq's speed.

Data flow:
- READS from DB (orders + qc_logs written by QC and Order agents)
- Aggregates today's stats via app.db.queries.fetch_daily_stats
- Asks LLM to format as readable Markdown
"""
from __future__ import annotations

import time
from datetime import date, datetime, timezone

from loguru import logger

from app.config.settings import get_settings
from app.db.queries import fetch_daily_stats
from app.db.session import get_session
from app.graph.state import AgentState
from app.llm.providers import get_llm
from app.models.schemas import ReportSummary

settings = get_settings()


async def _fetch_daily_stats_safe(target_date: date) -> dict:
    """Fetch from DB. Falls back to empty stats if DB is unavailable."""
    try:
        async with get_session() as session:
            return await fetch_daily_stats(session, target_date)
    except Exception as e:
        logger.warning(f"DB fetch failed in Report Agent, using empty stats: {e}")
        return {
            "date": target_date,
            "total_orders": 0,
            "total_qc_runs": 0,
            "defective_count": 0,
            "top_defects": [],
            "pending_orders": 0,
        }


SUMMARY_SYSTEM = """You are a factory operations analyst. Generate a concise daily Markdown report.

Style:
- Crisp executive summary at the top (2-3 sentences)
- Bullet points for key metrics
- Highlight anything needing attention (defect rate > 15%, overdue orders)
- Tone: professional but readable, no fluff
"""


async def _generate_summary_markdown(stats: dict) -> str:
    defect_rate = stats["defective_count"] / max(stats["total_qc_runs"], 1)
    user_msg = f"""Generate a daily report for {stats['date']}:

- Total orders: {stats['total_orders']}
- QC runs: {stats['total_qc_runs']}
- Defective items: {stats['defective_count']} ({defect_rate:.1%})
- Pending orders: {stats['pending_orders']}
- Top defect types: {stats['top_defects']}

Output ONLY the Markdown report, no preamble.
"""
    client = get_llm("groq")
    result = await client.complete_text(
        prompt=user_msg,
        model=settings.report_model,
        system=SUMMARY_SYSTEM,
        max_tokens=800,
        temperature=0.3,
    )
    return result.text or "Report generation failed."


async def report_node(state: AgentState) -> AgentState:
    start = time.perf_counter()
    trace_entry: dict = {"node": "report", "model": settings.report_model, "provider": "groq"}

    try:
        target_date = datetime.now(timezone.utc).date()
        stats = await _fetch_daily_stats_safe(target_date)
        markdown = await _generate_summary_markdown(stats)

        result = ReportSummary(
            report_date=target_date,
            total_orders=stats["total_orders"],
            total_qc_runs=stats["total_qc_runs"],
            defect_rate=stats["defective_count"] / max(stats["total_qc_runs"], 1),
            top_defects=stats["top_defects"],
            pending_orders=stats["pending_orders"],
            summary_markdown=markdown,
        )

        state["report_result"] = result
        trace_entry["latency_ms"] = int((time.perf_counter() - start) * 1000)
        logger.info(f"Report generated for {target_date}")

    except Exception as e:
        logger.exception(f"Report node failed: {e}")
        state["error"] = str(e)
        state["error_node"] = "report"
        trace_entry["error"] = str(e)
        trace_entry["latency_ms"] = int((time.perf_counter() - start) * 1000)

    state["metadata"]["trace"].append(trace_entry)
    return state


# ============================================================
# format_output — terminal node
# ============================================================


async def format_output_node(state: AgentState) -> AgentState:
    """Build human-readable response from whichever agent ran."""
    if state.get("error"):
        state["final_response"] = (
            f"⚠️ Error in {state.get('error_node', 'unknown')} node: {state['error']}"
        )
        return state

    if state.get("qc_result"):
        r = state["qc_result"]
        if r.is_defective:
            state["final_response"] = (
                f"❌ {r.recommendation.upper()} — {len(r.findings)} defect(s) found "
                f"(severity: {r.overall_severity}). {r.raw_description}"
            )
        else:
            state["final_response"] = f"✅ PASS — No defects detected. {r.raw_description}"
        return state

    if state.get("order_result"):
        o = state["order_result"]
        missing = f" Missing: {', '.join(o.missing_fields)}" if o.missing_fields else ""
        state["final_response"] = (
            f"📦 Order extracted: {o.model or '?'} size {o.size or '?'} x{o.quantity or '?'} "
            f"for {o.customer_name or '?'} by {o.deadline or '?'}.{missing}"
        )
        return state

    if state.get("report_result"):
        state["final_response"] = state["report_result"].summary_markdown
        return state

    state["final_response"] = (
        "I couldn't determine how to handle this request. "
        "Try uploading an image for QC, pasting an order email, or typing /report."
    )
    return state
