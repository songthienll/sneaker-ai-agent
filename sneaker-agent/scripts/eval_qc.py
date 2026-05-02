"""
Evaluate the QC Agent against annotated sneaker images.

Usage:
    python -m scripts.eval_qc                                    # uses default paths
    python -m scripts.eval_qc --images data/qc_samples
    python -m scripts.eval_qc --annotations data/qc_samples/annotations/annotations.jsonl

Setup (one-time):
    1. Place images under data/qc_samples/good/ and data/qc_samples/defective/<type>/
    2. Create data/qc_samples/annotations/annotations.jsonl
       (See data/qc_samples/annotations/SCHEMA.json for format)

Metrics:
- Binary classification (defective vs not): precision, recall, F1, accuracy
- Recommendation agreement (pass/rework/reject)
- Per-defect-type detection accuracy

Environment:
    GOOGLE_API_KEY required (QC Agent uses Gemini 2.5 Flash by default).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from loguru import logger

from app.agents.qc import _call_qc_model, _load_image
from app.config.settings import get_settings
from app.models.schemas import DefectFinding, QCResult
from scripts.metrics import FieldStats, percentile
from scripts.report_format import format_qc_eval_markdown


# ============================================================
# Annotation loading
# ============================================================


def load_annotations(annotations_path: Path) -> list[dict[str, Any]]:
    """Load JSONL annotations. Skip lines starting with `_` (schema docs)."""
    if not annotations_path.exists():
        raise FileNotFoundError(
            f"Annotations not found at {annotations_path}.\n"
            f"See {annotations_path.parent}/SCHEMA.json for the expected format."
        )

    annotations: list[dict[str, Any]] = []
    with annotations_path.open(encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as e:
                logger.warning(f"Skipping line {line_no}: invalid JSON ({e})")
                continue

            # Skip schema/comment entries (keys start with underscore)
            if any(k.startswith("_") for k in obj.keys()):
                continue

            for required in ("image_path", "is_defective", "expected_recommendation"):
                if required not in obj:
                    logger.warning(f"Skipping line {line_no}: missing {required}")
                    break
            else:
                annotations.append(obj)

    return annotations


# ============================================================
# Per-image evaluation
# ============================================================


async def evaluate_one_image(
    annotation: dict[str, Any],
    images_dir: Path,
) -> dict[str, Any]:
    """Run QC Agent on one image and score against ground truth."""
    image_path = images_dir / annotation["image_path"]
    outcome: dict[str, Any] = {
        "image_path": annotation["image_path"],
        "expected_is_defective": annotation["is_defective"],
        "expected_recommendation": annotation["expected_recommendation"],
        "expected_severity": annotation.get("expected_severity"),
        "expected_defect_types": annotation.get("expected_defect_types", []),
        "predicted": None,
        "error": None,
        "latency_ms": 0,
    }

    if not image_path.exists():
        outcome["error"] = f"Image not found: {image_path}"
        return outcome

    start = time.perf_counter()
    try:
        image_b64, media_type = _load_image(str(image_path))
        raw_output = await _call_qc_model(image_b64, media_type)

        # Validate via Pydantic (same as production path)
        findings = [DefectFinding(**f) for f in raw_output.get("findings", [])]
        result = QCResult(
            is_defective=raw_output["is_defective"],
            findings=findings,
            overall_severity=raw_output.get("overall_severity"),
            recommendation=raw_output["recommendation"],
            raw_description=raw_output["raw_description"],
            model_used=get_settings().qc_model,
            inference_ms=int((time.perf_counter() - start) * 1000),
        )
        outcome["predicted"] = result.model_dump()

    except Exception as e:
        logger.warning(f"[{annotation['image_path']}] failed: {e}")
        outcome["error"] = str(e)

    outcome["latency_ms"] = int((time.perf_counter() - start) * 1000)
    return outcome


# ============================================================
# Aggregation — QC-specific metrics
# ============================================================


def aggregate_qc_results(outcomes: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute QC-specific metrics: binary detection, recommendation agreement, defect types."""
    successful = [o for o in outcomes if o.get("error") is None and o.get("predicted")]

    # ---- Binary defect detection ----
    binary = FieldStats()
    for o in successful:
        exp = o["expected_is_defective"]
        pred = o["predicted"]["is_defective"]
        if pred and exp:
            binary.tp += 1
        elif pred and not exp:
            binary.fp += 1
        elif not pred and exp:
            binary.fn += 1
        else:
            binary.tn += 1

    # ---- Recommendation agreement ----
    rec_correct = sum(
        1 for o in successful
        if o["predicted"]["recommendation"] == o["expected_recommendation"]
    )
    rec_total = len(successful)

    # ---- Per-defect-type metrics ----
    # For each defect type: of all images annotated as having type X, how many did the model find?
    per_defect: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"tp": 0, "fp": 0, "fn": 0, "support": 0}
    )

    for o in successful:
        exp_types = set(o.get("expected_defect_types") or [])
        pred_types = {
            f["defect_type"] for f in o["predicted"].get("findings", [])
            if f["defect_type"] != "no_defect"
        }

        for dt in exp_types | pred_types:
            stat = per_defect[dt]
            if dt in exp_types:
                stat["support"] += 1
            if dt in pred_types and dt in exp_types:
                stat["tp"] += 1
            elif dt in pred_types and dt not in exp_types:
                stat["fp"] += 1
            elif dt not in pred_types and dt in exp_types:
                stat["fn"] += 1

    per_defect_metrics = {}
    for dt, s in per_defect.items():
        p = s["tp"] / (s["tp"] + s["fp"]) if (s["tp"] + s["fp"]) else 0
        r = s["tp"] / (s["tp"] + s["fn"]) if (s["tp"] + s["fn"]) else 0
        per_defect_metrics[dt] = {
            "precision": round(p, 4),
            "recall": round(r, 4),
            "support": s["support"],
        }

    # ---- Performance ----
    latencies = [o["latency_ms"] for o in outcomes]
    avg_latency = sum(latencies) / len(latencies) if latencies else 0

    return {
        "summary": {
            "total": len(outcomes),
            "successful": len(successful),
            "failed": len(outcomes) - len(successful),
            "binary": binary.to_dict(),
            "recommendation_accuracy": round(rec_correct / rec_total, 4) if rec_total else 0,
            "avg_latency_ms": round(avg_latency, 1),
            "p95_latency_ms": round(percentile(latencies, 95), 1),
        },
        "per_defect_type": per_defect_metrics,
        "sample_results": outcomes,
    }


# ============================================================
# Output writing
# ============================================================


def write_outputs(
    result_dict: dict[str, Any],
    output_dir: Path,
    *,
    model_name: str,
    provider: str,
    dataset_size: int,
) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    json_path = output_dir / f"qc_eval_{timestamp}.json"
    md_path = output_dir / f"qc_eval_{timestamp}.md"

    json_path.write_text(json.dumps(result_dict, indent=2, ensure_ascii=False))
    md_content = format_qc_eval_markdown(
        result_dict,
        model_name=model_name,
        provider=provider,
        dataset_size=dataset_size,
    )
    md_path.write_text(md_content)

    try:
        for name, target in [
            ("qc_eval_latest.json", json_path.name),
            ("qc_eval_latest.md", md_path.name),
        ]:
            link = output_dir / name
            if link.is_symlink() or link.exists():
                link.unlink()
            link.symlink_to(target)
    except OSError as e:
        logger.warning(f"Could not create latest symlinks: {e}")

    return json_path, md_path


def print_summary(result_dict: dict[str, Any]) -> None:
    s = result_dict["summary"]
    print()
    print("=" * 70)
    print("QC AGENT EVAL SUMMARY")
    print("=" * 70)
    print(f"Images:                {s['total']}")
    print(f"Successful inference:  {s['successful']}")
    print(f"Failed:                {s['failed']}")
    print()
    print("Binary defect detection:")
    print(f"  Precision:  {s['binary']['precision']:.3f}")
    print(f"  Recall:     {s['binary']['recall']:.3f}")
    print(f"  F1:         {s['binary']['f1']:.3f}")
    print(f"  Accuracy:   {s['binary']['accuracy']:.3f}")
    print()
    print(f"Recommendation accuracy: {s['recommendation_accuracy']*100:.1f}%")
    print()
    print(f"Avg latency: {s['avg_latency_ms']:.0f}ms (p95: {s['p95_latency_ms']:.0f}ms)")
    print()
    if result_dict.get("per_defect_type"):
        print("Per defect type:")
        for dt, m in result_dict["per_defect_type"].items():
            print(f"  {dt:20s} P={m['precision']:.2f} R={m['recall']:.2f} "
                  f"(support={m['support']})")
    print("=" * 70)


def main():
    parser = argparse.ArgumentParser(description="Evaluate the QC Agent")
    parser.add_argument(
        "--images",
        type=Path,
        default=Path("data/qc_samples"),
        help="Root directory containing the images",
    )
    parser.add_argument(
        "--annotations",
        type=Path,
        default=Path("data/qc_samples/annotations/annotations.jsonl"),
        help="Path to annotations JSONL file",
    )
    parser.add_argument(
        "--limit", type=int, help="Limit number of images (for smoke test)"
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=2,
        help="Concurrent QC calls (default 2; raise carefully — Gemini free is 1500/day)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("scripts/eval_results"),
        help="Output directory",
    )
    args = parser.parse_args()

    settings = get_settings()

    try:
        annotations = load_annotations(args.annotations)
    except FileNotFoundError as e:
        print(str(e), file=sys.stderr)
        print(
            "\n💡 Quick start: see data/qc_samples/annotations/SCHEMA.json for "
            "instructions on creating annotations.jsonl",
            file=sys.stderr,
        )
        sys.exit(1)

    if args.limit:
        annotations = annotations[: args.limit]

    if not annotations:
        print("No annotations found. Add some images and create annotations.jsonl.", file=sys.stderr)
        sys.exit(1)

    logger.info(f"Evaluating {len(annotations)} images")

    # Gemini free tier is 5 RPM; pace requests to stay under it.
    delay_s = float(os.environ.get("EVAL_DELAY_SECONDS", "13"))

    async def _run_all():
        sem = asyncio.Semaphore(args.concurrency)
        async def _bounded(a, idx):
            async with sem:
                if idx > 0 and args.concurrency == 1:
                    await asyncio.sleep(delay_s)
                return await evaluate_one_image(a, args.images)
        return await asyncio.gather(*[_bounded(a, i) for i, a in enumerate(annotations)])

    overall_start = time.perf_counter()
    outcomes = asyncio.run(_run_all())
    total_seconds = time.perf_counter() - overall_start
    logger.info(f"QC eval finished in {total_seconds:.1f}s")

    result_dict = aggregate_qc_results(outcomes)
    result_dict["summary"]["wall_time_seconds"] = round(total_seconds, 1)

    json_path, md_path = write_outputs(
        result_dict,
        args.output,
        model_name=settings.qc_model,
        provider="gemini",
        dataset_size=len(annotations),
    )

    print_summary(result_dict)
    # Avoid Unicode emoji on Windows cp1252 consoles.
    print(f"\nJSON:     {json_path}")
    print(f"Markdown: {md_path}")


if __name__ == "__main__":
    main()
