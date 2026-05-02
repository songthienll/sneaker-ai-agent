"""
Format eval results as Markdown — for README and CV.

This produces a self-contained block that can be pasted directly into:
- README.md
- CV bullet points (the summary section)
- Slack/email status updates
"""
from __future__ import annotations

from datetime import datetime
from typing import Any


def format_order_eval_markdown(
    result_dict: dict[str, Any],
    *,
    model_name: str,
    provider: str,
    dataset_size: int,
) -> str:
    """Format Order Agent eval results as Markdown."""
    summary = result_dict["summary"]
    field_metrics = result_dict["field_metrics"]
    em_by_diff = result_dict["exact_match_by_difficulty"]
    by_lang = result_dict["by_language"]

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M UTC")

    # Header
    lines = [
        "# Order Agent — Evaluation Report",
        "",
        f"**Model:** `{model_name}` via {provider}",
        f"**Dataset:** {dataset_size} hand-crafted emails (50/50 EN/VN, 60/30/10 clean/partial/edge)",
        f"**Generated:** {timestamp}",
        "",
        "## Summary",
        "",
        f"- **Macro F1:** {summary['macro_f1']:.3f}",
        f"- **Successful extractions:** {summary['successful_extractions']}/{summary['total_samples']} "
        f"({summary['successful_extractions']/summary['total_samples']*100:.1f}%)",
        f"- **Avg latency:** {summary['avg_latency_ms']:.0f}ms (p95: {summary['p95_latency_ms']:.0f}ms)",
        f"- **Total tokens:** {summary['total_input_tokens']:,} input + "
        f"{summary['total_output_tokens']:,} output",
    ]

    # Per-field breakdown
    lines += [
        "",
        "## Per-Field Metrics",
        "",
        "| Field | Precision | Recall | F1 | Accuracy | TP | FP | FN | TN |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for field_name, metrics in field_metrics.items():
        lines.append(
            f"| `{field_name}` | "
            f"{metrics['precision']:.3f} | {metrics['recall']:.3f} | "
            f"**{metrics['f1']:.3f}** | {metrics['accuracy']:.3f} | "
            f"{metrics['tp']} | {metrics['fp']} | {metrics['fn']} | {metrics['tn']} |"
        )

    # Difficulty breakdown
    lines += [
        "",
        "## Exact-Match Accuracy by Difficulty",
        "",
        "Exact match = ALL fields correct (no FP, no FN).",
        "",
        "| Difficulty | Correct | Total | Accuracy |",
        "|---|---|---|---|",
    ]
    for diff in ("clean", "partial", "edge"):
        if diff in em_by_diff:
            data = em_by_diff[diff]
            acc = data["correct"] / data["total"] if data["total"] else 0
            lines.append(
                f"| {diff} | {data['correct']} | {data['total']} | {acc*100:.1f}% |"
            )

    # Language breakdown
    lines += [
        "",
        "## Per-Language Performance",
        "",
        "| Language | Samples | Macro F1 |",
        "|---|---|---|",
    ]
    lang_labels = {"en": "English", "vi": "Vietnamese"}
    for lang, data in sorted(by_lang.items()):
        lines.append(
            f"| {lang_labels.get(lang, lang)} | {data['samples']} | "
            f"{data['macro_f1']:.3f} |"
        )

    # Failed samples
    failed = [s for s in result_dict.get("sample_results", []) if s.get("error")]
    if failed:
        lines += [
            "",
            "## Failed Samples",
            "",
            f"{len(failed)} samples raised errors:",
            "",
        ]
        for s in failed[:5]:  # show first 5
            lines.append(f"- `{s['sample_id']}`: {s['error']}")
        if len(failed) > 5:
            lines.append(f"- ... and {len(failed) - 5} more")

    # Notes
    lines += [
        "",
        "## Notes",
        "",
        "- `special_notes` uses **lenient** matching (presence/absence, not exact wording) — "
        "extraction often paraphrases ('urgent' vs 'ASAP').",
        "- All other fields require exact match (after normalization: lowercase + whitespace).",
        "- `customer_email` is matched case-insensitively after stripping.",
        "",
        "## How to reproduce",
        "",
        "```bash",
        "python -m scripts.eval_order --output scripts/eval_results/",
        "```",
    ]

    return "\n".join(lines)


def format_qc_eval_markdown(
    result_dict: dict[str, Any],
    *,
    model_name: str,
    provider: str,
    dataset_size: int,
) -> str:
    """Format QC Agent eval results as Markdown.

    QC eval uses different metrics:
    - Binary classification (defective vs not) → precision/recall/F1
    - Recommendation accuracy (pass/rework/reject)
    - Per-defect-type accuracy (when defective)
    """
    summary = result_dict["summary"]
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M UTC")

    lines = [
        "# QC Agent — Evaluation Report",
        "",
        f"**Model:** `{model_name}` via {provider}",
        f"**Dataset:** {dataset_size} annotated sneaker images",
        f"**Generated:** {timestamp}",
        "",
        "## Binary Defect Detection",
        "",
        f"- **Precision:** {summary['binary']['precision']:.3f}",
        f"- **Recall:** {summary['binary']['recall']:.3f}",
        f"- **F1:** {summary['binary']['f1']:.3f}",
        f"- **Accuracy:** {summary['binary']['accuracy']:.3f}",
        "",
        "## Recommendation Agreement",
        "",
        f"Match rate (predicted vs ground-truth pass/rework/reject): "
        f"**{summary['recommendation_accuracy']*100:.1f}%**",
        "",
        "## Defect Type Classification (when defective)",
        "",
    ]

    for dt, metrics in result_dict.get("per_defect_type", {}).items():
        lines.append(
            f"- `{dt}`: precision {metrics['precision']:.2f}, "
            f"recall {metrics['recall']:.2f} (n={metrics.get('support', '?')})"
        )

    lines += [
        "",
        "## Performance",
        "",
        f"- **Avg latency:** {summary['avg_latency_ms']:.0f}ms (p95: {summary['p95_latency_ms']:.0f}ms)",
        f"- **Successful inferences:** {summary['successful']}/{summary['total']}",
        "",
        "## How to reproduce",
        "",
        "```bash",
        "python -m scripts.eval_qc --images data/qc_samples --output scripts/eval_results/",
        "```",
    ]

    return "\n".join(lines)
