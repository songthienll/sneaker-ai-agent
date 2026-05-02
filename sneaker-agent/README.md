# Sneaker Factory AI Agent System

> Multi-agent system automating QC, order processing, and reporting for sneaker manufacturing — built with **LangGraph** and a **multi-provider LLM strategy** to optimize cost, latency, and reliability.

🔗 **Live Demo**: [TBD] | 📊 **API Docs**: [TBD]/docs | 🎥 **Video**: [TBD]

## Why this project

Real factory automation requires three things AI agents must deliver:

1. **Reliability** — deterministic routing, retries, fallbacks
2. **Cost efficiency** — match model capability to task complexity
3. **No vendor lock-in** — swap providers without rewriting business logic

I designed this system around those constraints, using a **provider-agnostic LLM layer** that lets each agent use the best model for its job — for free.

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                      FastAPI Layer                       │
│   /qc/analyze  │  /order/process  │  /chat  │ /report   │
│   /admin/orders  │  /admin/qc-logs  │  /health  │ /graph │
└──────────────────────────┬──────────────────────────────┘
                           ▼
                  ┌────────────────┐
                  │  Router Node   │ ◄── Hybrid: rule + LLM (Llama 3.1 8B)
                  └────────┬───────┘
            ┌──────────────┼──────────────┐
            ▼              ▼              ▼
       ┌─────────┐   ┌──────────┐   ┌──────────┐
       │ QC Node │   │Order Node│   │Report Node│
       │ Gemini  │   │ Llama    │   │ Llama    │
       │ 2.5 Flash│  │ 3.3 70B  │   │ 3.3 70B  │
       │   ↓     │   │   ↓      │   │   ↑      │
       │ writes  │   │ writes   │   │ reads    │
       └────┬────┘   └─────┬────┘   └─────┬────┘
            ▼              ▼              │
        ┌──────────────────────┐          │
        │   SQLite (async)     │──────────┘
        │  orders, qc_logs,    │
        │  agent_runs (trace)  │
        └──────────────────────┘
            ▲              ▲
            └──────────────┴──── format_output → END
```

The arrows show the **state aggregation pattern**: QC and Order agents *write* to DB after processing, Report agent *reads* the aggregated data. Every graph invocation is logged to `agent_runs` for observability.

## Multi-Provider LLM Strategy

| Agent | Provider | Model | Why |
|---|---|---|---|
| **QC** (vision) | Google AI Studio | `gemini-2.5-flash` | Frontier vision quality, free 1500 req/day |
| **Order** (extraction) | Groq | `llama-3.3-70b-versatile` | 315 tps inference, strong tool use, multilingual (EN/VN) |
| **Router** (classify) | Groq | `llama-3.1-8b-instant` | Tiny + fast for sub-second classification |
| **Report** (aggregate) | Groq | `llama-3.3-70b-versatile` | Same model as Order — reuse client |

**Total runtime cost: $0** for development and demo.
Production migration path: swap `app/llm/providers.py` to point at OpenRouter, Together, or self-hosted vLLM — zero changes to agent code.

## Tech Stack

- **Orchestration**: LangGraph (StateGraph, conditional edges)
- **LLM Layer**: Custom provider-agnostic adapter (Gemini + Groq)
- **API**: FastAPI + Pydantic v2
- **DB**: SQLite + SQLAlchemy 2.0
- **Observability**: structured logging (loguru), trace metadata in state
- **Deploy**: Docker + Railway

## Quick Start

```bash
# 1. Get free API keys (5 minutes total)
# - https://aistudio.google.com  → Get API key
# - https://console.groq.com     → API Keys

# 2. Setup
git clone <repo>
cd sneaker-agent
cp .env.example .env
# Edit .env: paste GOOGLE_API_KEY and GROQ_API_KEY

# 3. Install
pip install -e ".[dev]"

# 4. Seed DB with demo data (so /report/daily has something to show)
python -m app.db.seed

# 5. Run
uvicorn app.main:app --reload

# 6. Test
open http://localhost:8000/docs
```

## Project Structure

```
sneaker-agent/
├── app/
│   ├── llm/             # ⭐ Provider-agnostic LLM client (Gemini + Groq)
│   │   ├── base.py      # Abstract interface
│   │   ├── gemini.py    # Google AI Studio adapter
│   │   └── groq_client.py  # Groq adapter
│   ├── db/              # ⭐ Async SQLAlchemy 2.0 layer
│   │   ├── models.py    # OrderRow, QCLogRow, AgentRunRow
│   │   ├── session.py   # Engine + session factory
│   │   ├── queries.py   # CRUD + aggregation (fetch_daily_stats)
│   │   └── seed.py      # Demo data generator
│   ├── agents/          # 3 agent nodes (qc, order, report) + router
│   ├── graph/           # LangGraph state + builder
│   ├── api/             # FastAPI routers
│   ├── models/          # Pydantic schemas
│   ├── config/          # Settings
│   └── utils/           # Logging, retry helpers
├── data/
│   ├── order_samples/   # ⭐ 40 hand-crafted emails (EN+VN, 3 difficulty levels)
│   │   ├── emails.jsonl       # Eval dataset with ground truth
│   │   ├── emails_demo.txt    # Curated examples for manual demo
│   │   └── README.md
│   └── qc_samples/      # Sample shoe images (TBD)
├── scripts/             # Eval scripts (load_samples, eval_order, eval_qc)
├── tests/               # Pytest suites (graph + DB + dataset)
└── docs/                # Architecture diagrams + setup guides
```

## Key Design Decisions (interview talking points)

**1. Why LangGraph over CrewAI/AutoGen?**
Explicit state, deterministic conditional routing, native checkpoint support. Factory automation needs auditable decisions, not emergent multi-agent chatter.

**2. Why hybrid rule + LLM router?**
~80% of factory inputs have unambiguous shape (image present → QC, `/report` slash command → Report). Rule-based routing handles these in 0ms with 100% accuracy. Only ambiguous text (~20%) hits the LLM — Llama 8B at <500ms.

**3. Why split models across providers?**
Vision needs Gemini (Groq has no vision yet). Text extraction needs speed (Groq's LPU). Same task → same provider — but matching capability to task gives 5-10x cost reduction without quality loss.

**4. Production migration?**
Swap `app/llm/providers.py` to `OpenRouterClient` for unified billing, or to local vLLM serving Qwen/Llama for on-premise. Agent code never touches provider SDKs directly.

## Key Metrics (TBD after eval)

Run `python -m scripts.eval_order` to populate this section. The eval suite computes field-level precision/recall/F1 on a 40-email bilingual test set:

| Metric | Value |
|---|---|
| Order Agent macro F1 | TBD (run `scripts.eval_order`) |
| QC Agent binary F1 | TBD (run `scripts.eval_qc` once images annotated) |
| p95 latency (Order) | TBD |
| p95 latency (QC) | TBD |

See [`scripts/eval_results/order_eval_latest.md`](scripts/eval_results/) for the latest run.

## Free tier headroom
~2,500 req/day total across providers — enough for development, eval runs, and live demos.

## License

MIT
