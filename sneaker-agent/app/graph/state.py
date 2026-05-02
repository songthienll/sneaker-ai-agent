"""AgentState — central data structure passed between LangGraph nodes."""
from __future__ import annotations

from typing import Any, Literal, TypedDict

from app.models.schemas import OrderInfo, QCResult, ReportSummary

InputType = Literal["qc", "order", "report", "unknown"]


class AgentState(TypedDict, total=False):
    """Shared state across all nodes. `total=False` = all fields optional."""

    # Routing
    input_type: InputType
    raw_input: str | None
    image_path: str | None

    # Agent results
    qc_result: QCResult | None
    order_result: OrderInfo | None
    report_result: ReportSummary | None

    # Output
    final_response: str | None

    # Error handling
    error: str | None
    error_node: str | None

    # Observability
    metadata: dict[str, Any]


def init_state(
    raw_input: str | None = None,
    image_path: str | None = None,
) -> AgentState:
    return AgentState(
        raw_input=raw_input,
        image_path=image_path,
        qc_result=None,
        order_result=None,
        report_result=None,
        final_response=None,
        error=None,
        error_node=None,
        metadata={"trace": []},
    )
