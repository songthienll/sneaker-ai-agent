"""
Evaluate the Order Agent against the JSONL test set.

Usage:
    python -m scripts.eval_order
    python -m scripts.eval_order --limit 10           # quick smoke test
    python -m scripts.eval_order --lang vi            # subset
    python -m scripts.eval_order --difficulty edge    # only hard cases
    python -m scripts.eval_order --output scripts/eval_results/

Output files (in --output dir):
    order_eval_<timestamp>.json     # full results, machine-readable
    order_eval_<timestamp>.md       # CV-ready Markdown report
    order_eval_latest.json          # symlink to latest run
    order_eval_latest.md            # symlink to latest run

Environment:
    GROQ_API_KEY required (Order Agent uses Groq Llama 3.3 70B by default).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from loguru import logger

from app.agents.order import _call_order_model
from app.config.settings import get_settings
from app.models.schemas import OrderInfo
from scripts.load_samples import filter_samples, load_samples
from scripts.metrics import aggregate_results, score_extraction
from scripts.report_format import format_order_eval_markdown


async def evaluate_one_sample(sample) -> dict[str, Any]:
    """Run the agent on a single sample, score it, return outcome dict."""
    outcome: dict[str, Any] = {
        "sample_id": sample.id,
        "lang": sample.lang,
        "difficulty": sample.difficulty,
        "expected": sample.expected,
        "predicted": None,
        "error": None,
        "latency_ms": 0,
        "input_tokens": 0,
        "output_tokens": 0,
    }

    start = time.perf_counter()
    try:
        # Call the LLM directly via the agent's helper (skips DB persistence).
        # This isolates "extraction quality" from "DB writes".
        raw = await _call_order_model(sample.text)

        # Validate via Pydantic (same as production path)
        validated = OrderInfo(**raw)

        # Convert to plain dict for scoring
        # (deadline → ISO string for JSON-friendly comparison)
        pred_dict = validated.model_dump()
        if pred_dict.get("deadline") is not None:
            pred_dict["deadline"] = pred_dict["deadline"].isoformat()
        outcome["predicted"] = pred_dict

    except Exception as e:
        logger.warning(f"[{sample.id}] failed: {e}")
        outcome["error"] = str(e)

    outcome["latency_ms"] = int((time.perf_counter() - start) * 1000)

    # Score (works even if predicted is None — scores all as FN/TN)
    outcome["per_field_classification"] = score_extraction(
        outcome["predicted"], outcome["expected"]
    )
    return outcome


async def run_eval(
    *,
    lang: str | None = None,
    difficulty: str | None = None,
    limit: int | None = None,
    concurrency: int = 3,
) -> dict[str, Any]:
    """Run the full eval. Returns the aggregated result as a dict."""
    samples = load_samples()
    samples = filter_samples(
        samples,
        lang=lang,  # type: ignore[arg-type]
        difficulty=difficulty,  # type: ignore[arg-type]
    )
    if limit:
        samples = samples[:limit]

    logger.info(
        f"Evaluating {len(samples)} samples "
        f"(lang={lang or 'all'}, difficulty={difficulty or 'all'})"
    )

    # Bounded concurrency to respect Groq's 6000 tokens/min free tier
    sem = asyncio.Semaphore(concurrency)

    async def _bounded(s):
        async with sem:
            return await evaluate_one_sample(s)

    overall_start = time.perf_counter()
    outcomes = await asyncio.gather(*[_bounded(s) for s in samples])
    total_seconds = time.perf_counter() - overall_start

    logger.info(f"Eval finished in {total_seconds:.1f}s")

    result = aggregate_results(outcomes)
    result_dict = result.to_dict()
    result_dict["summary"]["wall_time_seconds"] = round(total_seconds, 1)
    return result_dict


def write_outputs(
    result_dict: dict[str, Any],
    output_dir: Path,
    *,
    model_name: str,
    provider: str,
    dataset_size: int,
) -> tuple[Path, Path]:
    """Write JSON + Markdown reports. Return (json_path, md_path)."""
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    json_path = output_dir / f"order_eval_{timestamp}.json"
    md_path = output_dir / f"order_eval_{timestamp}.md"

    # JSON: full machine-readable results
    json_path.write_text(json.dumps(result_dict, indent=2, ensure_ascii=False))

    # Markdown: human-readable summary
    md_content = format_order_eval_markdown(
        result_dict,
        model_name=model_name,
        provider=provider,
        dataset_size=dataset_size,
    )
    md_path.write_text(md_content)

    # "Latest" symlinks for easy access (best-effort; may fail on Windows)
    try:
        latest_json = output_dir / "order_eval_latest.json"
        latest_md = output_dir / "order_eval_latest.md"
        for link in (latest_json, latest_md):
            if link.is_symlink() or link.exists():
                link.unlink()
        latest_json.symlink_to(json_path.name)
        latest_md.symlink_to(md_path.name)
    except OSError as e:
        logger.warning(f"Could not create latest symlinks: {e}")

    return json_path, md_path


def print_summary(result_dict: dict[str, Any]) -> None:
    """Quick console summary at the end of a run."""
    s = result_dict["summary"]
    print()
    print("=" * 70)
    print("ORDER AGENT EVAL SUMMARY")
    print("=" * 70)
    print(f"Samples:           {s['total_samples']}")
    print(f"Successful:        {s['successful_extractions']} "
          f"({s['successful_extractions']/s['total_samples']*100:.1f}%)")
    print(f"Failed:            {s['failed_extractions']}")
    print(f"Macro F1:          {s['macro_f1']:.3f}")
    print(f"Avg latency:       {s['avg_latency_ms']:.0f}ms (p95: {s['p95_latency_ms']:.0f}ms)")
    print(f"Tokens used:       {s['total_input_tokens']:,} in + "
          f"{s['total_output_tokens']:,} out")
    print()
    print("Per-field F1:")
    for f, m in result_dict["field_metrics"].items():
        print(f"  {f:20s} {m['f1']:.3f} (P={m['precision']:.2f} R={m['recall']:.2f})")
    print()
    print("Exact-match by difficulty:")
    for diff, data in result_dict["exact_match_by_difficulty"].items():
        acc = data["correct"] / data["total"] if data["total"] else 0
        print(f"  {diff:10s} {data['correct']}/{data['total']} ({acc*100:.1f}%)")
    print("=" * 70)


def main():
    parser = argparse.ArgumentParser(description="Evaluate the Order Agent")
    parser.add_argument("--lang", choices=["en", "vi"], help="Filter by language")
    parser.add_argument(
        "--difficulty",
        choices=["clean", "partial", "edge"],
        help="Filter by difficulty",
    )
    parser.add_argument(
        "--format",
        choices=["email", "chat"],
        help="Filter by message format (email or chat)",
    )
    parser.add_argument(
        "--limit", type=int, help="Limit number of samples (for smoke testing)"
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=3,
        help="Concurrent agent calls (default 3; raise carefully — Groq free tier is 6K tok/min)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("scripts/eval_results"),
        help="Output directory",
    )
    args = parser.parse_args()

    settings = get_settings()
    samples = filter_samples(
        load_samples(),
        lang=args.lang,
        difficulty=args.difficulty,
    )
    if args.limit:
        samples = samples[: args.limit]
    dataset_size = len(samples)

    if dataset_size == 0:
        print("No samples match the filter.", file=sys.stderr)
        sys.exit(2)

    result_dict = asyncio.run(
        run_eval(
            lang=args.lang,
            difficulty=args.difficulty,
            limit=args.limit,
            concurrency=args.concurrency,
        )
    )

    json_path, md_path = write_outputs(
        result_dict,
        args.output,
        model_name=settings.order_model,
        provider="groq",
        dataset_size=dataset_size,
    )

    print_summary(result_dict)
    print(f"\n📄 JSON:     {json_path}")
    print(f"📝 Markdown: {md_path}")


if __name__ == "__main__":
    main()
