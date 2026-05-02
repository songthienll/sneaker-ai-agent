"""
Order Agent — extract structured order info from raw text (email/chat).

Provider: Groq (Llama 3.3 70B Versatile)
Why Groq + Llama 3.3 70B?
- 315 tps inference (the fastest free option for 70B-class models)
- Llama 3.3 has strong tool use (89% BFCL)
- Strong multilingual support — handles Vietnamese order emails
- Free 1000 req/day is plenty for an MVP demo

Multilingual: leverages user's prior Tiki RAG / PhoBERT experience.
"""
from __future__ import annotations

import time

from loguru import logger
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.config.settings import get_settings
from app.db.queries import insert_order
from app.db.session import get_session
from app.graph.state import AgentState
from app.llm.base import ToolSpec
from app.llm.providers import get_llm
from app.models.schemas import OrderInfo

settings = get_settings()


ORDER_TOOL = ToolSpec(
    name="extract_order",
    description=(
        "Extract sneaker order details from the customer message. "
        "If a field is not present, omit it. List omitted fields in `missing_fields`."
    ),
    # All numeric/array fields accept string OR native type — small Llama
    # tool-callers occasionally emit "7" instead of 7 or "special_notes"
    # instead of ["special_notes"], which Groq's tool validator rejects
    # with HTTP 400. We coerce to the canonical type in Python below.
    parameters={
        "type": "object",
        "properties": {
            "customer_name": {"type": "string"},
            "customer_email": {"type": "string"},
            "model": {"type": "string", "description": "Sneaker model name e.g., 'Air Max 90'"},
            "color": {"type": "string"},
            "size": {
                "type": ["integer", "string"],
                "description": "EU size 20-50. Convert from US/UK if needed.",
            },
            "quantity": {"type": ["integer", "string"]},
            "deadline": {
                "type": "string",
                "description": "ISO date YYYY-MM-DD. Resolve relative dates to absolute.",
            },
            "special_notes": {"type": "string"},
            "missing_fields": {
                "type": ["array", "string"],
                "items": {"type": "string"},
            },
            "confidence": {"type": ["number", "string"]},
        },
        "required": ["missing_fields", "confidence"],
    },
)


def _coerce_order_payload(raw: dict) -> dict:
    """Defensively normalize the LLM tool-call payload before Pydantic.

    Llama 3.3 70B occasionally emits strings where ints/arrays are expected,
    or aggregates multi-order content (e.g. size="41, 42, 43"). We pick the
    first plausible value rather than crashing.
    """
    import re

    out = dict(raw)

    # size / quantity → first integer in the string, or None
    for key in ("size", "quantity"):
        v = out.get(key)
        if isinstance(v, str):
            m = re.search(r"\d+", v)
            out[key] = int(m.group()) if m else None

    # confidence → float, clamp 0..1
    if isinstance(out.get("confidence"), str):
        try:
            out["confidence"] = float(out["confidence"])
        except ValueError:
            out["confidence"] = 0.5

    # missing_fields → list[str]
    mf = out.get("missing_fields")
    if isinstance(mf, str):
        out["missing_fields"] = [s.strip() for s in mf.split(",") if s.strip()]
    elif mf is None:
        out["missing_fields"] = []

    return out


SYSTEM_PROMPT = """You are an order processing assistant for a sneaker factory.

Extract order details from customer messages. Input may be in English or Vietnamese.

The message format may be:

1. FORMAL EMAIL (B2B factory orders from retailers/brands):
   - Has subject line, formal greeting, structured layout
   - Complete information, professional tone
   - Example: "Subject: New Order\\n\\nHello, please prepare 2 pairs..."

2. CASUAL CHAT MESSAGE (B2C retail inquiries via Zalo/Messenger/SMS):
   - Short, informal, may lack punctuation
   - Vietnamese chat slang: "shop ơi", "ad", "ib", "dc k", "nha", "trc"
   - English chat slang: "yo", "pls", "thx", "u", "lmk", "sz" (size)
   - May omit capitalization
   - Example: "shop ơi 2 đôi air max 90 size 42 trắng nhé"

Extraction rules (apply to BOTH formats):
- ONLY extract what is explicitly stated. NEVER invent values.
- For chat slang: "sz 42" = size 42, "trc 15/6" = before 2026-06-15
- For abbreviated dates ("6/20", "20/6"), assume current year if ambiguous
- Vietnamese names: preserve diacritics ("Phạm Văn Đức" not "Pham Van Duc")
- Phone numbers in chat → put in special_notes, not customer_email
- US/UK sizes → convert to EU (US 9 men ≈ EU 42-43), note in special_notes
- Resolve relative dates ("next Friday", "thứ 6 tuần sau") if context allows
- Always populate missing_fields with names of unstated attributes
- Set confidence < 0.6 if message is ambiguous or seems unrelated to ordering
- Always call the extract_order tool — never reply in plain text
"""


@retry(
    stop=stop_after_attempt(2),
    wait=wait_exponential(multiplier=1, min=1, max=4),
    retry=retry_if_exception_type((TimeoutError, ConnectionError)),
    reraise=True,
)
async def _call_order_model(text: str) -> dict:
    client = get_llm("groq")
    result = await client.complete_with_tool(
        prompt=f"Extract order info from:\n\n{text}",
        tool=ORDER_TOOL,
        model=settings.order_model,
        system=SYSTEM_PROMPT,
        max_tokens=512,
    )
    if result.tool_args is None:
        raise ValueError("Groq did not return tool call for order extraction")
    return result.tool_args


async def order_node(state: AgentState) -> AgentState:
    start = time.perf_counter()
    trace_entry: dict = {"node": "order", "model": settings.order_model, "provider": "groq"}

    text = state.get("raw_input")
    if not text:
        state["error"] = "Order node called without raw_input"
        state["error_node"] = "order"
        trace_entry["error"] = state["error"]
        state["metadata"]["trace"].append(trace_entry)
        return state

    try:
        raw = await _call_order_model(text)
        result = OrderInfo(**_coerce_order_payload(raw))

        # Recompute missing_fields from actual extracted values — the LLM
        # otherwise tends to enumerate all field names regardless of whether
        # the value was filled, producing false-positive "missing" warnings.
        _ALL_FIELDS = (
            "customer_name", "customer_email", "model", "color",
            "size", "quantity", "deadline", "special_notes",
        )
        result.missing_fields = [
            f for f in _ALL_FIELDS
            if getattr(result, f, None) in (None, "")
        ]
        state["order_result"] = result

        elapsed_ms = int((time.perf_counter() - start) * 1000)
        trace_entry["latency_ms"] = elapsed_ms
        trace_entry["confidence"] = result.confidence
        trace_entry["missing_fields_count"] = len(result.missing_fields)
        logger.info(
            f"Order extracted: model={result.model}, size={result.size}, "
            f"qty={result.quantity}, missing={result.missing_fields}"
        )

        # Persist to DB. Same swallow-and-warn pattern as QC node.
        try:
            async with get_session() as session:
                order_row = await insert_order(session, result, raw_input=text)
                trace_entry["order_id"] = order_row.id
        except Exception as db_err:
            logger.warning(f"Order persistence failed (non-fatal): {db_err}")
            trace_entry["db_warning"] = str(db_err)

    except Exception as e:
        logger.exception(f"Order node failed: {e}")
        state["error"] = str(e)
        state["error_node"] = "order"
        trace_entry["error"] = str(e)
        trace_entry["latency_ms"] = int((time.perf_counter() - start) * 1000)

    state["metadata"]["trace"].append(trace_entry)
    return state
