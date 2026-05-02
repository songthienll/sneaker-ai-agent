"""
Graph builder — wires all agent nodes into a LangGraph StateGraph.

Topology:
    START → router → [qc | order | report | unknown] → format_output → END
"""
from __future__ import annotations

from langgraph.graph import END, START, StateGraph
from loguru import logger

from app.agents.order import order_node
from app.agents.qc import qc_node
from app.agents.report import format_output_node, report_node
from app.agents.router import route_after_classification, router_node
from app.graph.state import AgentState


async def unknown_node(state: AgentState) -> AgentState:
    state["final_response"] = (
        "🤔 I couldn't determine the right workflow. Please:\n"
        "- Upload an image for QC analysis\n"
        "- Paste a customer order email/message\n"
        "- Type `/report` for the daily summary"
    )
    return state


def build_graph():
    """Construct and compile the LangGraph."""
    workflow = StateGraph(AgentState)

    workflow.add_node("router", router_node)
    workflow.add_node("qc", qc_node)
    workflow.add_node("order", order_node)
    workflow.add_node("report", report_node)
    workflow.add_node("unknown", unknown_node)
    workflow.add_node("format_output", format_output_node)

    workflow.add_edge(START, "router")
    workflow.add_conditional_edges(
        "router",
        route_after_classification,
        {
            "qc": "qc",
            "order": "order",
            "report": "report",
            "unknown": "unknown",
        },
    )
    workflow.add_edge("qc", "format_output")
    workflow.add_edge("order", "format_output")
    workflow.add_edge("report", "format_output")
    workflow.add_edge("unknown", "format_output")
    workflow.add_edge("format_output", END)

    compiled = workflow.compile()
    logger.info("LangGraph compiled successfully")
    return compiled


graph = build_graph()


def get_mermaid_diagram() -> str:
    try:
        return graph.get_graph().draw_mermaid()
    except Exception as e:
        logger.warning(f"Could not generate mermaid: {e}")
        return ""
