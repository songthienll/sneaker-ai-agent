"""
End-to-end test of the eval pipeline using mocks.

These tests run the full eval logic (load samples → score → aggregate → format)
WITHOUT calling any real LLM API. This catches integration bugs without
costing API credits.
"""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from scripts import eval_order
from scripts.metrics import EVAL_FIELDS
from scripts.report_format import format_order_eval_markdown


# ============================================================
# Mocked LLM call → simulates a perfect or imperfect agent
# ============================================================


async def _perfect_call_order_model(text: str) -> dict:
    """Fake agent that returns the ground truth based on text content.

    Hack: we encode the expected output in the text via a sentinel marker.
    The eval pipeline doesn't know about this — it just sees a dict back.
    """
    # In real test we patch with closure that has access to current sample
    raise NotImplementedError("Use the contextual mock below")


@pytest.mark.asyncio
async def test_evaluate_one_sample_perfect_agent(monkeypatch):
    """If agent returns ground truth verbatim, every field should be TP."""
    from scripts import eval_order as eo
    from scripts.load_samples import OrderSample

    sample = OrderSample(
        id="test_01",
        lang="en",
        difficulty="clean",
        text="Order 2 Air Max 90 size 42",
        expected={
            "customer_name": "John",
            "customer_email": "john@a.com",
            "model": "Air Max 90",
            "color": "white",
            "size": 42,
            "quantity": 2,
            "deadline": "2026-06-15",
            "special_notes": None,
            "missing_fields": [],
            "confidence": 0.95,
        },
    )

    async def fake_call(text):
        # Return what the OrderInfo schema accepts (deadline as ISO string)
        return {
            "customer_name": "John",
            "customer_email": "john@a.com",
            "model": "Air Max 90",
            "color": "white",
            "size": 42,
            "quantity": 2,
            "deadline": "2026-06-15",
            "special_notes": None,
            "missing_fields": [],
            "confidence": 0.95,
        }

    monkeypatch.setattr(eo, "_call_order_model", fake_call)
    outcome = await eo.evaluate_one_sample(sample)

    assert outcome["error"] is None
    assert outcome["predicted"] is not None
    per_field = outcome["per_field_classification"]
    # All fields should be TP or TN
    assert all(v in ("tp", "tn") for v in per_field.values()), per_field


@pytest.mark.asyncio
async def test_evaluate_one_sample_failed_extraction(monkeypatch):
    """If agent raises, outcome should still score (everything FN/TN)."""
    from scripts import eval_order as eo
    from scripts.load_samples import OrderSample

    sample = OrderSample(
        id="test_fail",
        lang="vi",
        difficulty="clean",
        text="some text",
        expected={
            "customer_name": "Test",
            "customer_email": "test@a.com",
            "model": "Air Max",
            "color": None,
            "size": 42,
            "quantity": 1,
            "deadline": "2026-06-15",
            "special_notes": None,
            "missing_fields": ["color"],
            "confidence": 1.0,
        },
    )

    async def fake_call(text):
        raise RuntimeError("simulated API failure")

    monkeypatch.setattr(eo, "_call_order_model", fake_call)
    outcome = await eo.evaluate_one_sample(sample)

    assert outcome["error"] == "simulated API failure"
    assert outcome["predicted"] is None
    # Populated expected fields → FN; null → TN
    pf = outcome["per_field_classification"]
    assert pf["customer_name"] == "fn"
    assert pf["color"] == "tn"
    assert pf["size"] == "fn"


# ============================================================
# Markdown formatting
# ============================================================


def test_markdown_report_renders():
    """Smoke test: format_order_eval_markdown produces valid Markdown."""
    fake_result = {
        "summary": {
            "total_samples": 40,
            "successful_extractions": 38,
            "failed_extractions": 2,
            "macro_f1": 0.875,
            "avg_latency_ms": 612,
            "p95_latency_ms": 1100,
            "total_input_tokens": 12000,
            "total_output_tokens": 4000,
        },
        "field_metrics": {
            f: {
                "tp": 30,
                "fp": 2,
                "fn": 3,
                "tn": 5,
                "precision": 0.94,
                "recall": 0.91,
                "f1": 0.92,
                "accuracy": 0.875,
            }
            for f in EVAL_FIELDS
        },
        "exact_match_by_difficulty": {
            "clean": {"correct": 22, "total": 24},
            "partial": {"correct": 8, "total": 12},
            "edge": {"correct": 1, "total": 4},
        },
        "by_language": {
            "en": {"macro_f1": 0.89, "samples": 20},
            "vi": {"macro_f1": 0.86, "samples": 20},
        },
        "sample_results": [],
    }

    md = format_order_eval_markdown(
        fake_result,
        model_name="llama-3.3-70b-versatile",
        provider="groq",
        dataset_size=40,
    )

    # Verify key content present
    assert "# Order Agent — Evaluation Report" in md
    assert "Macro F1" in md
    assert "0.875" in md
    assert "Per-Field Metrics" in md
    assert "Exact-Match Accuracy" in md
    assert "English" in md
    assert "Vietnamese" in md
    assert "llama-3.3-70b-versatile" in md


def test_markdown_no_failed_samples_section_when_clean():
    """Don't show 'Failed Samples' section if there were none."""
    fake_result = {
        "summary": {
            "total_samples": 5,
            "successful_extractions": 5,
            "failed_extractions": 0,
            "macro_f1": 1.0,
            "avg_latency_ms": 500,
            "p95_latency_ms": 600,
            "total_input_tokens": 1000,
            "total_output_tokens": 500,
        },
        "field_metrics": {f: {"tp": 5, "fp": 0, "fn": 0, "tn": 0, "precision": 1.0, "recall": 1.0, "f1": 1.0, "accuracy": 1.0} for f in EVAL_FIELDS},
        "exact_match_by_difficulty": {"clean": {"correct": 5, "total": 5}},
        "by_language": {"en": {"macro_f1": 1.0, "samples": 5}},
        "sample_results": [
            {"sample_id": "s1", "error": None},
        ],
    }
    md = format_order_eval_markdown(
        fake_result, model_name="x", provider="y", dataset_size=5
    )
    assert "## Failed Samples" not in md


# ============================================================
# Output file writing
# ============================================================


def test_write_outputs_creates_files(tmp_path):
    fake_result = {
        "summary": {
            "total_samples": 1,
            "successful_extractions": 1,
            "failed_extractions": 0,
            "macro_f1": 1.0,
            "avg_latency_ms": 100,
            "p95_latency_ms": 100,
            "total_input_tokens": 50,
            "total_output_tokens": 20,
        },
        "field_metrics": {f: {"tp": 1, "fp": 0, "fn": 0, "tn": 0, "precision": 1.0, "recall": 1.0, "f1": 1.0, "accuracy": 1.0} for f in EVAL_FIELDS},
        "exact_match_by_difficulty": {"clean": {"correct": 1, "total": 1}},
        "by_language": {"en": {"macro_f1": 1.0, "samples": 1}},
        "sample_results": [],
    }

    json_path, md_path = eval_order.write_outputs(
        fake_result,
        tmp_path,
        model_name="llama-3.3-70b-versatile",
        provider="groq",
        dataset_size=1,
    )

    assert json_path.exists()
    assert md_path.exists()

    # JSON should be parseable
    parsed = json.loads(json_path.read_text())
    assert parsed["summary"]["macro_f1"] == 1.0

    # Markdown should be non-empty
    assert len(md_path.read_text()) > 100

    # Latest symlinks should point to these
    latest_json = tmp_path / "order_eval_latest.json"
    latest_md = tmp_path / "order_eval_latest.md"
    if latest_json.is_symlink():
        assert latest_json.resolve() == json_path.resolve()
        assert latest_md.resolve() == md_path.resolve()
