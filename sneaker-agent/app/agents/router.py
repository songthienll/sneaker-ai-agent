"""
Router node — first stop for every request.

Hybrid strategy:
1. Rule-based fast path (image present? slash command?) — 0ms, 100% accurate
2. LLM fallback for ambiguous text — Llama 3.1 8B on Groq, <500ms

Why Llama 3.1 8B for routing?
- Classification is a discriminative task — small model is enough
- Groq inference is so fast that even with HTTP roundtrip we stay <800ms p95
- Free tier (Groq) handles thousands of routing calls per day
"""
from __future__ import annotations

import time
from typing import Literal

from loguru import logger
from pydantic import BaseModel, Field

from app.config.settings import get_settings
from app.graph.state import AgentState, InputType
from app.llm.base import ToolSpec
from app.llm.providers import get_llm

settings = get_settings()


CLASSIFY_TOOL = ToolSpec(
    name="classify_intent",
    description=(
        "Classify the user's message into one of the factory workflow categories. "
        "Always pick the BEST match, even if uncertain."
    ),
    parameters={
        "type": "object",
        "properties": {
            "category": {
                "type": "string",
                "enum": ["qc", "order", "report", "unknown"],
                "description": (
                    "qc = quality control / defect inspection. "
                    "order = customer placing or asking about a sneaker order. "
                    "report = request for daily/factory metrics summary. "
                    "unknown = none of the above."
                ),
            },
            "reasoning": {
                "type": "string",
                "description": "Brief 1-sentence justification.",
            },
        },
        "required": ["category", "reasoning"],
    },
)


class ClassifyResult(BaseModel):
    category: InputType
    reasoning: str = Field(default="")


# ----- Rule-based fast path -----

REPORT_TRIGGERS = ("/report", "daily report", "show me report", "báo cáo")


def _rule_based_classify(state: AgentState) -> InputType | None:
    if state.get("image_path"):
        return "qc"

    text = (state.get("raw_input") or "").strip().lower()
    if not text:
        return "unknown"

    if any(text.startswith(t) for t in REPORT_TRIGGERS):
        return "report"

    return None


# ----- LLM classify -----


async def _llm_classify(text: str) -> ClassifyResult:
    """Call Groq Llama 3.1 8B with tool use."""
    try:
        client = get_llm("groq")
        result = await client.complete_with_tool(
            prompt=f"Classify this factory message:\n\n---\n{text}\n---\n\nUse the classify_intent tool. Be decisive.",
            tool=CLASSIFY_TOOL,
            model=settings.router_model,
            max_tokens=256,
        )
        if result.tool_args:
            return ClassifyResult(**result.tool_args)
        logger.warning("Router LLM returned no tool call")
        return ClassifyResult(category="unknown", reasoning="no tool call")

    except Exception as e:
        logger.exception(f"Router LLM failed: {e}")
        return ClassifyResult(category="unknown", reasoning=f"error: {e}")


# ----- Node -----


async def router_node(state: AgentState) -> AgentState:
    start = time.perf_counter()
    trace_entry: dict = {"node": "router"}

    rule_result = _rule_based_classify(state)
    if rule_result is not None:
        trace_entry["method"] = "rule"
        trace_entry["classification"] = rule_result
        trace_entry["latency_ms"] = int((time.perf_counter() - start) * 1000)
        state["metadata"]["trace"].append(trace_entry)
        state["input_type"] = rule_result
        logger.info(f"Router (rule): {rule_result}")
        return state

    text = state.get("raw_input") or ""
    result = await _llm_classify(text)

    trace_entry["method"] = "llm"
    trace_entry["model"] = settings.router_model
    trace_entry["provider"] = "groq"
    trace_entry["classification"] = result.category
    trace_entry["reasoning"] = result.reasoning
    trace_entry["latency_ms"] = int((time.perf_counter() - start) * 1000)
    state["metadata"]["trace"].append(trace_entry)
    state["input_type"] = result.category
    logger.info(f"Router (llm): {result.category} — {result.reasoning}")
    return state


def route_after_classification(state: AgentState) -> Literal["qc", "order", "report", "unknown"]:
    """Conditional edge mapping: state['input_type'] → next node name."""
    return state.get("input_type", "unknown")  # type: ignore[return-value]
