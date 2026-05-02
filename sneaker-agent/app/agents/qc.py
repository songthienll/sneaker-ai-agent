"""
QC Agent — vision-based defect detection on sneaker images.

Provider: Google AI Studio (Gemini 2.5 Flash)
Why: free 1500 req/day, frontier-class vision quality, native function calling.

Pipeline:
1. Load image → base64 (downsample to control token cost)
2. Call Gemini with structured tool schema
3. Validate via Pydantic
4. Retry on transient errors via tenacity
"""
from __future__ import annotations

import base64
import io
import time
from pathlib import Path

from loguru import logger
from PIL import Image
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.config.settings import get_settings
from app.db.queries import insert_qc_log
from app.db.session import get_session
from app.graph.state import AgentState
from app.llm.base import ImagePart, ToolSpec
from app.llm.providers import get_llm
from app.models.schemas import DefectFinding, QCResult

settings = get_settings()


QC_TOOL = ToolSpec(
    name="report_defects",
    description=(
        "Report all visual defects found on the sneaker. "
        "If the shoe is in perfect condition, return is_defective=false with empty findings."
    ),
    parameters={
        "type": "object",
        "properties": {
            "is_defective": {"type": "boolean"},
            "findings": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "defect_type": {
                            "type": "string",
                            "enum": [
                                "scratch",
                                "stitching_defect",
                                "sole_damage",
                                "color_mismatch",
                                "glue_residue",
                                "deformation",
                                "dirty",
                                "other",
                                "no_defect",
                            ],
                        },
                        "location": {"type": "string"},
                        "severity": {
                            "type": "string",
                            "enum": ["low", "medium", "high", "critical"],
                        },
                        "confidence": {"type": "number"},
                        "description": {"type": "string"},
                    },
                    "required": [
                        "defect_type",
                        "location",
                        "severity",
                        "confidence",
                        "description",
                    ],
                },
            },
            "overall_severity": {
                "type": "string",
                "enum": ["low", "medium", "high", "critical"],
            },
            "recommendation": {
                "type": "string",
                "enum": ["pass", "rework", "reject"],
            },
            "raw_description": {"type": "string"},
        },
        "required": ["is_defective", "findings", "recommendation", "raw_description"],
    },
)


SYSTEM_PROMPT = """You are an expert sneaker quality control inspector at a manufacturing facility.

Your job: examine the provided image of a sneaker and report ANY visible defects.

Defect categories:
- scratch: surface marks, scuffs, abrasions
- stitching_defect: loose threads, broken stitches, uneven seams
- sole_damage: cracks, separation, irregular wear on outsole/midsole
- color_mismatch: inconsistent dyeing, fading, color bleeding
- glue_residue: visible adhesive overflow
- deformation: warping, asymmetry, collapsed structure
- dirty: stains, dust, foreign material
- other: anything else worth flagging

Severity:
- low: cosmetic, ship as-is
- medium: noticeable, may need rework
- high: customer would reject
- critical: safety/functional issue, never ship

Be CONSERVATIVE: only flag what you can clearly see.
Be DECISIVE: each finding needs a confident severity and location.
Always call the report_defects tool — never reply in plain text.
"""


def _load_image(image_path: str) -> tuple[str, str]:
    """Load image, downsample to max 1024px, return (base64, media_type)."""
    path = Path(image_path)
    if not path.exists():
        raise FileNotFoundError(f"Image not found: {image_path}")

    img = Image.open(path).convert("RGB")
    max_dim = 1024  # smaller than Claude version — Gemini handles smaller well, costs fewer tokens
    if max(img.size) > max_dim:
        img.thumbnail((max_dim, max_dim))

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    encoded = base64.standard_b64encode(buf.getvalue()).decode("utf-8")
    return encoded, "image/jpeg"


@retry(
    stop=stop_after_attempt(2),
    wait=wait_exponential(multiplier=1, min=1, max=4),
    retry=retry_if_exception_type((TimeoutError, ConnectionError)),
    reraise=True,
)
async def _call_qc_model(image_b64: str, media_type: str) -> dict:
    """Call Gemini 2.5 Flash with vision + structured tool."""
    client = get_llm("gemini")
    result = await client.complete_with_tool(
        prompt="Inspect this sneaker thoroughly. Use the report_defects tool.",
        tool=QC_TOOL,
        model=settings.qc_model,
        system=SYSTEM_PROMPT,
        image=ImagePart(base64_data=image_b64, media_type=media_type),
        max_tokens=1024,
    )

    if result.tool_args is None:
        raise ValueError("Gemini did not return a tool call for QC")

    return result.tool_args


async def qc_node(state: AgentState) -> AgentState:
    start = time.perf_counter()
    trace_entry: dict = {"node": "qc", "model": settings.qc_model, "provider": "gemini"}

    image_path = state.get("image_path")
    if not image_path:
        state["error"] = "QC node called without image_path"
        state["error_node"] = "qc"
        trace_entry["error"] = state["error"]
        state["metadata"]["trace"].append(trace_entry)
        return state

    try:
        image_b64, media_type = _load_image(image_path)
        raw_output = await _call_qc_model(image_b64, media_type)

        findings = [DefectFinding(**f) for f in raw_output.get("findings", [])]
        elapsed_ms = int((time.perf_counter() - start) * 1000)

        result = QCResult(
            is_defective=raw_output["is_defective"],
            findings=findings,
            overall_severity=raw_output.get("overall_severity"),
            recommendation=raw_output["recommendation"],
            raw_description=raw_output["raw_description"],
            model_used=settings.qc_model,
            inference_ms=elapsed_ms,
        )

        state["qc_result"] = result
        trace_entry["latency_ms"] = elapsed_ms
        trace_entry["is_defective"] = result.is_defective
        trace_entry["recommendation"] = result.recommendation
        logger.info(f"QC: {result.recommendation} — {len(findings)} finding(s)")

        # Persist to DB so Report Agent can aggregate later.
        # We swallow DB errors so a transient DB issue doesn't fail the whole graph —
        # the user still gets their QC result, we just lose this row in analytics.
        try:
            async with get_session() as session:
                qc_row = await insert_qc_log(session, result, image_path=image_path)
                trace_entry["qc_log_id"] = qc_row.id
        except Exception as db_err:
            logger.warning(f"QC log persistence failed (non-fatal): {db_err}")
            trace_entry["db_warning"] = str(db_err)

    except Exception as e:
        logger.exception(f"QC node failed: {e}")
        state["error"] = str(e)
        state["error_node"] = "qc"
        trace_entry["error"] = str(e)
        trace_entry["latency_ms"] = int((time.perf_counter() - start) * 1000)

    state["metadata"]["trace"].append(trace_entry)
    return state
