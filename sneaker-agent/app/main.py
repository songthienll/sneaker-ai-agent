"""FastAPI application entrypoint."""
from __future__ import annotations

import os
import shutil
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from loguru import logger

from app.config.settings import get_settings
from app.db.queries import insert_agent_run
from app.db.session import get_session, init_db
from app.graph.builder import get_mermaid_diagram, graph
from app.graph.state import AgentState, init_state
from app.models.schemas import (
    ChatRequest,
    ChatResponse,
    OrderProcessRequest,
    OrderProcessResponse,
    QCAnalyzeResponse,
    ReportResponse,
)

settings = get_settings()
UPLOAD_DIR = Path("data/uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(
        f"Starting Sneaker Agent — env={settings.app_env} "
        f"qc_model={settings.qc_model} order_model={settings.order_model}"
    )
    # Create DB tables if they don't exist (idempotent)
    await init_db()

    # On a fresh deploy (Railway / Vercel preview / first Docker run) the
    # mounted DB volume is empty. Seed demo data so the Report tab and
    # /admin endpoints aren't blank. Set AUTO_SEED=false to disable.
    if os.environ.get("AUTO_SEED", "true").lower() == "true":
        try:
            from app.db.queries import list_orders
            async with get_session() as session:
                existing = await list_orders(session, limit=1)
            if not existing:
                logger.info("DB empty — auto-seeding demo data")
                from app.db.seed import seed
                await seed()
        except Exception as e:
            logger.warning(f"Auto-seed skipped (non-fatal): {e}")

    yield
    logger.info("Shutting down")


app = FastAPI(
    title="Sneaker Factory AI Agent",
    description=(
        "Multi-agent system for QC, orders, and reporting. "
        "Built with LangGraph + multi-provider LLM strategy (Gemini + Groq)."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

# CORS — local dev origins always allowed. Add the deployed frontend URL via
# the FRONTEND_ORIGIN env var (comma-separated for multiple). Example:
#   FRONTEND_ORIGIN=https://sneaker-agent.vercel.app,https://staging.example.com
_local_origins = [
    "http://localhost:5173",  # Vite dev
    "http://localhost:3000",  # Next.js dev (just in case)
    "http://localhost:4173",  # Vite preview
]
_extra_origins = [
    o.strip() for o in os.environ.get("FRONTEND_ORIGIN", "").split(",") if o.strip()
]
# Vercel auto-generates preview URLs with random hashes per deploy
# (e.g. sneaker-ai-agent-i3dxshhq1-songthienlls-projects.vercel.app),
# so allow any *.vercel.app subdomain in addition to the explicit list.
_origin_regex = os.environ.get("FRONTEND_ORIGIN_REGEX", r"https://.*\.vercel\.app")
app.add_middleware(
    CORSMiddleware,
    allow_origins=_local_origins + _extra_origins,
    allow_origin_regex=_origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================
# Helper: log every graph invocation to agent_runs table
# ============================================================


async def _log_run(final_state: AgentState) -> None:
    """Persist an AgentRun row for observability. Errors are non-fatal."""
    try:
        trace = final_state.get("metadata", {}).get("trace", [])
        async with get_session() as session:
            await insert_agent_run(
                session,
                input_type=final_state.get("input_type", "unknown"),
                success=final_state.get("error") is None,
                trace=trace,
                error=final_state.get("error"),
                error_node=final_state.get("error_node"),
            )
    except Exception as e:
        logger.warning(f"agent_runs logging failed (non-fatal): {e}")


@app.get("/health")
async def health() -> dict:
    return {
        "status": "ok",
        "env": settings.app_env,
        "models": {
            "qc": settings.qc_model,
            "order": settings.order_model,
            "router": settings.router_model,
            "report": settings.report_model,
        },
    }


@app.get("/graph", response_class=PlainTextResponse)
async def show_graph() -> str:
    return get_mermaid_diagram() or "Graph visualization unavailable."


@app.post("/qc/analyze", response_model=QCAnalyzeResponse)
async def qc_analyze(image: UploadFile = File(...)) -> QCAnalyzeResponse:
    if not image.content_type or not image.content_type.startswith("image/"):
        raise HTTPException(400, "File must be an image")

    suffix = Path(image.filename or "img.jpg").suffix or ".jpg"
    saved_path = UPLOAD_DIR / f"{uuid.uuid4().hex}{suffix}"
    with saved_path.open("wb") as f:
        shutil.copyfileobj(image.file, f)

    state = init_state(image_path=str(saved_path))
    state["input_type"] = "qc"

    try:
        final_state = await graph.ainvoke(state)
    except Exception as e:
        logger.exception("Graph invocation failed")
        return QCAnalyzeResponse(success=False, error=str(e))

    await _log_run(final_state)
    return QCAnalyzeResponse(
        success=final_state.get("error") is None,
        result=final_state.get("qc_result"),
        error=final_state.get("error"),
        trace=final_state.get("metadata", {}).get("trace", []),
    )


@app.post("/order/process", response_model=OrderProcessResponse)
async def order_process(req: OrderProcessRequest) -> OrderProcessResponse:
    state = init_state(raw_input=req.text)
    state["input_type"] = "order"

    try:
        final_state = await graph.ainvoke(state)
    except Exception as e:
        logger.exception("Graph invocation failed")
        return OrderProcessResponse(success=False, error=str(e))

    await _log_run(final_state)
    return OrderProcessResponse(
        success=final_state.get("error") is None,
        result=final_state.get("order_result"),
        error=final_state.get("error"),
        trace=final_state.get("metadata", {}).get("trace", []),
    )


@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest) -> ChatResponse:
    state = init_state(raw_input=req.text, image_path=req.image_path)
    final_state = await graph.ainvoke(state)
    await _log_run(final_state)
    return ChatResponse(
        routed_to=final_state.get("input_type", "unknown"),
        response=final_state.get("final_response", ""),
        trace=final_state.get("metadata", {}).get("trace", []),
    )


@app.get("/report/daily", response_model=ReportResponse)
async def report_daily() -> ReportResponse:
    state = init_state(raw_input="/report")
    state["input_type"] = "report"

    try:
        final_state = await graph.ainvoke(state)
    except Exception as e:
        return ReportResponse(success=False, error=str(e))

    await _log_run(final_state)
    return ReportResponse(
        success=final_state.get("error") is None,
        report=final_state.get("report_result"),
        error=final_state.get("error"),
    )


# ============================================================
# Admin / inspection endpoints (read-only DB views)
# ============================================================


@app.get("/admin/orders")
async def admin_list_orders(status: str | None = None, limit: int = 20) -> dict:
    """List recent orders. Useful for verifying agent persistence works."""
    from app.db.queries import list_orders

    async with get_session() as session:
        rows = await list_orders(session, status=status, limit=limit)
        return {
            "count": len(rows),
            "orders": [
                {
                    "id": r.id,
                    "created_at": r.created_at.isoformat(),
                    "customer_name": r.customer_name,
                    "model": r.model,
                    "size": r.size,
                    "quantity": r.quantity,
                    "status": r.status,
                    "deadline": r.deadline.isoformat() if r.deadline else None,
                }
                for r in rows
            ],
        }


@app.get("/admin/qc-logs")
async def admin_list_qc_logs(is_defective: bool | None = None, limit: int = 20) -> dict:
    """List recent QC logs."""
    from app.db.queries import list_qc_logs

    async with get_session() as session:
        rows = await list_qc_logs(session, is_defective=is_defective, limit=limit)
        return {
            "count": len(rows),
            "qc_logs": [
                {
                    "id": r.id,
                    "created_at": r.created_at.isoformat(),
                    "is_defective": r.is_defective,
                    "recommendation": r.recommendation,
                    "overall_severity": r.overall_severity,
                    "n_findings": len(r.findings or []),
                    "model_used": r.model_used,
                    "inference_ms": r.inference_ms,
                }
                for r in rows
            ],
        }
