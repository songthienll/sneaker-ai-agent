"""
Field-level evaluation metrics for structured extraction.

For each field (model, size, quantity, etc.) we compute confusion-matrix-style
counts across the dataset, then derive precision / recall / F1.

Definitions (per field):
- TP: ground-truth has a value AND prediction matches
- FP: prediction has a value but ground-truth is null OR values differ
- FN: ground-truth has a value but prediction is null
- TN: both ground-truth and prediction are null

Precision = TP / (TP + FP)  → "when the model extracts X, how often is it right?"
Recall    = TP / (TP + FN)  → "when the email contains X, how often does the model catch it?"
F1        = 2*P*R / (P+R)
Accuracy  = (TP + TN) / total → harder fields naturally score lower

Why these specific metrics for order extraction?
- A factory cares MORE about precision than recall: a wrong model name causes
  shipping the wrong shoe (expensive); a missed quantity just triggers human follow-up.
- Per-field breakdown reveals WHICH fields are hard (usually deadline > color > model).
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any


# Fields we evaluate. Excludes meta fields like missing_fields, confidence, _note.
EVAL_FIELDS = (
    "customer_name",
    "customer_email",
    "model",
    "color",
    "size",
    "quantity",
    "deadline",
    "special_notes",
)


@dataclass
class FieldStats:
    """Per-field confusion counts."""

    tp: int = 0
    fp: int = 0
    fn: int = 0
    tn: int = 0

    @property
    def total(self) -> int:
        return self.tp + self.fp + self.fn + self.tn

    @property
    def precision(self) -> float:
        denom = self.tp + self.fp
        return self.tp / denom if denom > 0 else 0.0

    @property
    def recall(self) -> float:
        denom = self.tp + self.fn
        return self.tp / denom if denom > 0 else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if (p + r) > 0 else 0.0

    @property
    def accuracy(self) -> float:
        return (self.tp + self.tn) / self.total if self.total > 0 else 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "tp": self.tp,
            "fp": self.fp,
            "fn": self.fn,
            "tn": self.tn,
            "precision": round(self.precision, 4),
            "recall": round(self.recall, 4),
            "f1": round(self.f1, 4),
            "accuracy": round(self.accuracy, 4),
        }


@dataclass
class EvalResult:
    """Aggregate eval results for a run."""

    total_samples: int
    successful_extractions: int  # samples where the agent didn't error
    failed_extractions: int

    # Per-field metrics
    field_stats: dict[str, FieldStats] = field(default_factory=dict)

    # Per-difficulty exact-match (all fields correct)
    exact_match_by_difficulty: dict[str, dict[str, int]] = field(default_factory=dict)

    # Per-language breakdown (overall F1 per lang)
    by_language: dict[str, dict[str, float]] = field(default_factory=dict)

    # Per-sample details for debugging
    sample_results: list[dict[str, Any]] = field(default_factory=list)

    # Performance
    avg_latency_ms: float = 0.0
    p95_latency_ms: float = 0.0
    total_input_tokens: int = 0
    total_output_tokens: int = 0

    def macro_f1(self) -> float:
        """Average F1 across all fields (unweighted)."""
        if not self.field_stats:
            return 0.0
        return sum(s.f1 for s in self.field_stats.values()) / len(self.field_stats)

    def to_dict(self) -> dict[str, Any]:
        return {
            "summary": {
                "total_samples": self.total_samples,
                "successful_extractions": self.successful_extractions,
                "failed_extractions": self.failed_extractions,
                "macro_f1": round(self.macro_f1(), 4),
                "avg_latency_ms": round(self.avg_latency_ms, 1),
                "p95_latency_ms": round(self.p95_latency_ms, 1),
                "total_input_tokens": self.total_input_tokens,
                "total_output_tokens": self.total_output_tokens,
            },
            "field_metrics": {f: s.to_dict() for f, s in self.field_stats.items()},
            "exact_match_by_difficulty": self.exact_match_by_difficulty,
            "by_language": self.by_language,
            "sample_results": self.sample_results,
        }


# ============================================================
# Comparison helpers (the "are these equal?" question is harder than it looks)
# ============================================================


def _normalize_string(s: Any) -> str:
    """Lowercase + strip + collapse whitespace. Used for fuzzy text match."""
    if s is None:
        return ""
    return " ".join(str(s).lower().split())


def _values_equal(field_name: str, predicted: Any, expected: Any) -> bool:
    """Field-aware equality. Some fields tolerate variation, others must be exact.

    - customer_email: exact match after lowercase
    - customer_name: normalized string match (case/whitespace insensitive)
    - model: normalized string match
    - color: normalized — accepts cross-language ("white" vs "trắng" treated as different,
            but "White" vs "white" is same)
    - size, quantity: exact int match
    - deadline: exact ISO date match
    - special_notes: lenient — only check both null or both non-null
    """
    # Both null: equal
    if predicted is None and expected is None:
        return True

    # One null, the other not: different
    if (predicted is None) != (expected is None):
        return False

    # Now both are non-null
    if field_name in ("size", "quantity"):
        try:
            return int(predicted) == int(expected)
        except (TypeError, ValueError):
            return False

    if field_name == "customer_email":
        return _normalize_string(predicted) == _normalize_string(expected)

    if field_name == "deadline":
        # Allow date object or ISO string
        return str(predicted) == str(expected)

    if field_name == "special_notes":
        # Lenient: just require both to have content, don't check exact wording
        # Rationale: paraphrasing is acceptable here (e.g., "urgent" vs "ASAP")
        return bool(predicted) == bool(expected)

    # Default: normalized string compare
    return _normalize_string(predicted) == _normalize_string(expected)


def classify_field(field_name: str, predicted: Any, expected: Any) -> str:
    """Return one of: tp, fp, fn, tn for this (field, predicted, expected)."""
    pred_has_value = predicted is not None and predicted != ""
    exp_has_value = expected is not None and expected != ""

    if pred_has_value and exp_has_value:
        return "tp" if _values_equal(field_name, predicted, expected) else "fp"

    if pred_has_value and not exp_has_value:
        return "fp"

    if not pred_has_value and exp_has_value:
        return "fn"

    return "tn"


# ============================================================
# Main scoring loop
# ============================================================


def score_extraction(
    predicted: dict[str, Any] | None,
    expected: dict[str, Any],
) -> dict[str, str]:
    """Score one sample — return {field_name: tp|fp|fn|tn}.

    If predicted is None (extraction failed), every populated expected field
    becomes FN, every null expected field becomes TN.
    """
    result: dict[str, str] = {}
    for field_name in EVAL_FIELDS:
        exp_val = expected.get(field_name)
        pred_val = (predicted or {}).get(field_name)
        result[field_name] = classify_field(field_name, pred_val, exp_val)
    return result


def is_exact_match(per_field_results: dict[str, str]) -> bool:
    """True if every field is TP or TN (no FP/FN)."""
    return all(r in ("tp", "tn") for r in per_field_results.values())


def percentile(values: list[float], p: float) -> float:
    """Compute the p-th percentile. p in [0, 100]."""
    if not values:
        return 0.0
    sorted_vals = sorted(values)
    idx = int(len(sorted_vals) * p / 100)
    idx = min(idx, len(sorted_vals) - 1)
    return sorted_vals[idx]


def aggregate_results(
    sample_outcomes: list[dict[str, Any]],
) -> EvalResult:
    """Aggregate per-sample results into final EvalResult.

    Each sample_outcome is a dict with:
        sample_id, lang, difficulty, predicted, expected, error, latency_ms,
        input_tokens, output_tokens
    """
    total = len(sample_outcomes)
    successful = sum(1 for s in sample_outcomes if s.get("error") is None)

    # Per-field aggregation
    field_stats: dict[str, FieldStats] = {f: FieldStats() for f in EVAL_FIELDS}

    # Per-difficulty exact-match counters
    em_by_diff: dict[str, dict[str, int]] = defaultdict(lambda: {"correct": 0, "total": 0})

    # Per-language F1 helpers — collect FieldStats per language
    lang_field_stats: dict[str, dict[str, FieldStats]] = defaultdict(
        lambda: {f: FieldStats() for f in EVAL_FIELDS}
    )

    latencies: list[float] = []
    total_input_tokens = 0
    total_output_tokens = 0

    for s in sample_outcomes:
        per_field = s.get("per_field_classification", {})
        # Update global counts
        for f, label in per_field.items():
            stat = field_stats[f]
            setattr(stat, label, getattr(stat, label) + 1)

        # Update per-lang counts
        lang = s.get("lang", "?")
        for f, label in per_field.items():
            stat = lang_field_stats[lang][f]
            setattr(stat, label, getattr(stat, label) + 1)

        # Exact match by difficulty
        diff = s.get("difficulty", "?")
        em_by_diff[diff]["total"] += 1
        if s.get("error") is None and is_exact_match(per_field):
            em_by_diff[diff]["correct"] += 1

        latencies.append(s.get("latency_ms", 0))
        total_input_tokens += s.get("input_tokens", 0)
        total_output_tokens += s.get("output_tokens", 0)

    # Per-language summary: macro F1
    by_language: dict[str, dict[str, float]] = {}
    for lang, stats_dict in lang_field_stats.items():
        f1s = [s.f1 for s in stats_dict.values()]
        by_language[lang] = {
            "macro_f1": round(sum(f1s) / len(f1s), 4) if f1s else 0.0,
            "samples": sum(1 for s in sample_outcomes if s.get("lang") == lang),
        }

    return EvalResult(
        total_samples=total,
        successful_extractions=successful,
        failed_extractions=total - successful,
        field_stats=field_stats,
        exact_match_by_difficulty=dict(em_by_diff),
        by_language=by_language,
        sample_results=sample_outcomes,
        avg_latency_ms=sum(latencies) / len(latencies) if latencies else 0.0,
        p95_latency_ms=percentile(latencies, 95),
        total_input_tokens=total_input_tokens,
        total_output_tokens=total_output_tokens,
    )
