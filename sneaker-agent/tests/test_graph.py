"""Smoke tests for the graph and router rules. Run: pytest tests/"""
from __future__ import annotations

import pytest

from app.graph.state import init_state


@pytest.mark.asyncio
async def test_graph_compiles():
    """Graph should be importable and compiled."""
    from app.graph.builder import graph
    assert graph is not None


@pytest.mark.asyncio
async def test_router_rule_image_path():
    """If image_path is set, router should classify as 'qc' without LLM."""
    from app.agents.router import router_node

    state = init_state(image_path="/fake/path.jpg")
    result = await router_node(state)
    assert result["input_type"] == "qc"
    # Verify no LLM was called (rule-based path)
    trace = result["metadata"]["trace"][-1]
    assert trace["method"] == "rule"


@pytest.mark.asyncio
async def test_router_rule_report_command():
    """Slash command should route to report without LLM."""
    from app.agents.router import router_node

    state = init_state(raw_input="/report today")
    result = await router_node(state)
    assert result["input_type"] == "report"
    assert result["metadata"]["trace"][-1]["method"] == "rule"


@pytest.mark.asyncio
async def test_router_empty_input():
    """Empty input → unknown via rule."""
    from app.agents.router import router_node

    state = init_state(raw_input="")
    result = await router_node(state)
    assert result["input_type"] == "unknown"


@pytest.mark.asyncio
async def test_unknown_path_produces_response():
    """Unknown classification still produces a final_response."""
    from app.agents.report import format_output_node
    from app.graph.builder import unknown_node

    state = init_state(raw_input="hello there")
    state["input_type"] = "unknown"

    state = await unknown_node(state)
    state = await format_output_node(state)
    assert state["final_response"] is not None
    assert len(state["final_response"]) > 0


def test_provider_factory():
    """Provider factory returns correct singleton clients."""
    from app.llm.providers import get_llm

    # Singleton check
    g1 = get_llm("gemini")
    g2 = get_llm("gemini")
    assert g1 is g2

    # Provider name correctness
    groq_client = get_llm("groq")
    assert groq_client.name == "groq"


def test_provider_for_model():
    """Heuristic model→provider mapping."""
    from app.llm.providers import provider_for_model

    assert provider_for_model("gemini-2.5-flash") == "gemini"
    assert provider_for_model("llama-3.3-70b-versatile") == "groq"
    assert provider_for_model("llama-3.1-8b-instant") == "groq"
