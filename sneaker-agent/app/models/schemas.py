"""Pydantic v2 schemas for agent outputs and API requests/responses.

These schemas are provider-agnostic: they describe WHAT the agents produce,
independent of HOW they call the LLM.
"""
from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator


# ============================================================
# QC Agent
# ============================================================

DefectType = Literal[
    "scratch",
    "stitching_defect",
    "sole_damage",
    "color_mismatch",
    "glue_residue",
    "deformation",
    "dirty",
    "other",
    "no_defect",
]

Severity = Literal["low", "medium", "high", "critical"]


class DefectFinding(BaseModel):
    defect_type: DefectType = Field(description="Category of the defect")
    location: str = Field(description="Where on the shoe (e.g., 'upper toe')")
    severity: Severity
    confidence: float = Field(ge=0.0, le=1.0)
    description: str


class QCResult(BaseModel):
    is_defective: bool
    findings: list[DefectFinding] = Field(default_factory=list)
    overall_severity: Severity | None = None
    recommendation: Literal["pass", "rework", "reject"]
    raw_description: str
    model_used: str
    inference_ms: int


# ============================================================
# Order Agent
# ============================================================


class OrderInfo(BaseModel):
    customer_name: str | None = None
    customer_email: str | None = None
    model: str | None = None
    color: str | None = None
    size: int | None = Field(default=None, ge=20, le=50)
    quantity: int | None = Field(default=None, ge=1)
    deadline: date | None = None
    special_notes: str | None = None
    missing_fields: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0, default=1.0)

    @field_validator("customer_email")
    @classmethod
    def validate_email(cls, v: str | None) -> str | None:
        if v is None:
            return None
        if "@" not in v:
            return None
        return v.lower().strip()


# ============================================================
# Report Agent
# ============================================================


class ReportSummary(BaseModel):
    report_date: date
    total_orders: int
    total_qc_runs: int
    defect_rate: float = Field(ge=0.0, le=1.0)
    top_defects: list[dict] = Field(default_factory=list)
    pending_orders: int
    summary_markdown: str


# ============================================================
# API request/response models
# ============================================================


class QCAnalyzeResponse(BaseModel):
    success: bool
    result: QCResult | None = None
    error: str | None = None
    trace: list[dict] = Field(default_factory=list)


class OrderProcessRequest(BaseModel):
    text: str = Field(min_length=1)


class OrderProcessResponse(BaseModel):
    success: bool
    result: OrderInfo | None = None
    error: str | None = None
    trace: list[dict] = Field(default_factory=list)


class ChatRequest(BaseModel):
    text: str = Field(min_length=1)
    image_path: str | None = None


class ChatResponse(BaseModel):
    routed_to: str
    response: str
    trace: list[dict] = Field(default_factory=list)


class ReportResponse(BaseModel):
    success: bool
    report: ReportSummary | None = None
    error: str | None = None
