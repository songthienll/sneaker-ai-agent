"""
Tests for scripts/metrics.py — confusion matrix logic must be exactly right.

If these fail, eval reports are unreliable. So we test:
- Each TP/FP/FN/TN classification individually
- Field-aware equality (size as int, email lowercase, etc.)
- Aggregation and edge cases (empty results, all-failed run)
"""
from __future__ import annotations

import pytest

from scripts.metrics import (
    EVAL_FIELDS,
    FieldStats,
    aggregate_results,
    classify_field,
    is_exact_match,
    percentile,
    score_extraction,
)


# ============================================================
# classify_field — the heart of the metrics
# ============================================================


def test_classify_both_match():
    assert classify_field("model", "Air Max 90", "Air Max 90") == "tp"


def test_classify_both_match_case_insensitive():
    assert classify_field("model", "air max 90", "Air Max 90") == "tp"


def test_classify_predicted_wrong_value():
    assert classify_field("model", "Stan Smith", "Air Max 90") == "fp"


def test_classify_predicted_extra():
    """Model invented a value the email didn't contain."""
    assert classify_field("customer_name", "John", None) == "fp"


def test_classify_predicted_missed():
    """Email had a value, model missed it."""
    assert classify_field("customer_name", None, "John") == "fn"


def test_classify_both_null():
    assert classify_field("special_notes", None, None) == "tn"


def test_classify_size_int_equality():
    assert classify_field("size", 42, 42) == "tp"
    assert classify_field("size", "42", 42) == "tp"  # str/int coerced
    assert classify_field("size", 41, 42) == "fp"


def test_classify_email_lowercase():
    assert classify_field("customer_email", "John@Mail.COM", "john@mail.com") == "tp"


def test_classify_deadline_iso_string():
    assert classify_field("deadline", "2026-06-15", "2026-06-15") == "tp"
    assert classify_field("deadline", "2026-06-15", "2026-06-16") == "fp"


def test_classify_special_notes_lenient():
    """special_notes uses lenient matching: presence vs absence."""
    # Both have content (paraphrase OK)
    assert classify_field("special_notes", "urgent", "ASAP") == "tp"
    # One has, one doesn't
    assert classify_field("special_notes", "urgent", None) == "fp"
    assert classify_field("special_notes", None, "urgent") == "fn"
    # Both None
    assert classify_field("special_notes", None, None) == "tn"


def test_classify_empty_string_treated_as_null():
    """Empty string should NOT count as a value."""
    assert classify_field("customer_name", "", "John") == "fn"
    assert classify_field("customer_name", "", None) == "tn"


# ============================================================
# FieldStats arithmetic
# ============================================================


def test_field_stats_perfect():
    s = FieldStats(tp=10, fp=0, fn=0, tn=5)
    assert s.precision == 1.0
    assert s.recall == 1.0
    assert s.f1 == 1.0


def test_field_stats_all_wrong():
    s = FieldStats(tp=0, fp=5, fn=5, tn=0)
    assert s.precision == 0.0
    assert s.recall == 0.0
    assert s.f1 == 0.0


def test_field_stats_zero_division_safe():
    """When tp=fp=fn=tn=0, no division-by-zero crash."""
    s = FieldStats()
    assert s.precision == 0.0
    assert s.recall == 0.0
    assert s.f1 == 0.0
    assert s.accuracy == 0.0


def test_field_stats_typical_case():
    s = FieldStats(tp=8, fp=2, fn=1, tn=9)
    assert s.precision == pytest.approx(0.8, abs=0.01)
    assert s.recall == pytest.approx(0.8889, abs=0.01)
    assert s.f1 == pytest.approx(0.842, abs=0.01)


# ============================================================
# score_extraction — full sample
# ============================================================


def test_score_extraction_perfect():
    expected = {
        "customer_name": "John",
        "customer_email": "john@a.com",
        "model": "Air Max 90",
        "color": "white",
        "size": 42,
        "quantity": 2,
        "deadline": "2026-06-15",
        "special_notes": None,
    }
    predicted = dict(expected)
    result = score_extraction(predicted, expected)
    assert all(v in ("tp", "tn") for v in result.values())
    assert is_exact_match(result)


def test_score_extraction_predicted_none():
    """When extraction failed entirely, all populated fields → FN, nulls → TN."""
    expected = {
        "customer_name": "John",
        "customer_email": None,
        "model": "Air Max 90",
        "size": 42,
        "quantity": None,
        "deadline": None,
        "color": None,
        "special_notes": None,
    }
    result = score_extraction(None, expected)
    assert result["customer_name"] == "fn"
    assert result["model"] == "fn"
    assert result["size"] == "fn"
    assert result["customer_email"] == "tn"
    assert result["quantity"] == "tn"


def test_is_exact_match_with_one_fp():
    """A single FP breaks exact match."""
    per_field = {f: "tp" for f in EVAL_FIELDS}
    per_field["color"] = "fp"
    assert is_exact_match(per_field) is False


# ============================================================
# Aggregation
# ============================================================


def _make_outcome(
    sample_id: str,
    lang: str,
    difficulty: str,
    per_field: dict[str, str],
    *,
    error: str | None = None,
    latency_ms: int = 1000,
):
    return {
        "sample_id": sample_id,
        "lang": lang,
        "difficulty": difficulty,
        "per_field_classification": per_field,
        "error": error,
        "latency_ms": latency_ms,
        "input_tokens": 100,
        "output_tokens": 50,
    }


def test_aggregate_basic():
    outcomes = [
        _make_outcome("s1", "en", "clean", {f: "tp" for f in EVAL_FIELDS}),
        _make_outcome("s2", "vi", "clean", {f: "tp" for f in EVAL_FIELDS}),
        _make_outcome(
            "s3",
            "en",
            "partial",
            {**{f: "tp" for f in EVAL_FIELDS}, "color": "fn"},
        ),
    ]
    result = aggregate_results(outcomes)

    assert result.total_samples == 3
    assert result.successful_extractions == 3

    # Color has 1 FN, 2 TP → recall = 2/3
    color_stats = result.field_stats["color"]
    assert color_stats.tp == 2
    assert color_stats.fn == 1

    # Exact match: s1 and s2 perfect, s3 has a FN
    assert result.exact_match_by_difficulty["clean"]["correct"] == 2
    assert result.exact_match_by_difficulty["partial"]["correct"] == 0


def test_aggregate_with_failed_sample():
    outcomes = [
        _make_outcome("s1", "en", "clean", {f: "tp" for f in EVAL_FIELDS}),
        _make_outcome(
            "s2",
            "vi",
            "edge",
            {f: "fn" for f in EVAL_FIELDS},
            error="Timeout",
        ),
    ]
    result = aggregate_results(outcomes)
    assert result.successful_extractions == 1
    assert result.failed_extractions == 1


def test_aggregate_per_language():
    outcomes = [
        _make_outcome("s1", "en", "clean", {f: "tp" for f in EVAL_FIELDS}),
        _make_outcome("s2", "vi", "clean", {f: "fp" for f in EVAL_FIELDS}),
    ]
    result = aggregate_results(outcomes)
    assert "en" in result.by_language
    assert "vi" in result.by_language
    assert result.by_language["en"]["macro_f1"] > result.by_language["vi"]["macro_f1"]


# ============================================================
# Percentile
# ============================================================


def test_percentile_empty():
    assert percentile([], 95) == 0.0


def test_percentile_typical():
    values = list(range(1, 101))  # 1..100
    p50 = percentile(values, 50)
    p95 = percentile(values, 95)
    assert 49 <= p50 <= 51
    assert 94 <= p95 <= 96


def test_percentile_single_value():
    assert percentile([42.0], 95) == 42.0
