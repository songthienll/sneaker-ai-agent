"""Dataset integrity tests for data/order_samples/emails.jsonl.

Catches issues like: missing fields in expected, wrong difficulty distribution,
malformed JSON, etc. — runs without hitting any LLM API.
"""
from __future__ import annotations

import pytest

from scripts.load_samples import dataset_stats, filter_samples, load_samples


@pytest.fixture(scope="module")
def samples():
    return load_samples()


def test_dataset_loads(samples):
    assert len(samples) == 56, "Expected 56 samples (40 emails + 16 chat)"


def test_lang_distribution(samples):
    """Verify 50/50 EN/VN split overall."""
    stats = dataset_stats(samples)
    assert stats["by_lang"]["en"] == 28
    assert stats["by_lang"]["vi"] == 28


def test_difficulty_distribution(samples):
    """Verify difficulty mix."""
    stats = dataset_stats(samples)
    assert stats["by_difficulty"]["clean"] == 31
    assert stats["by_difficulty"]["partial"] == 19
    assert stats["by_difficulty"]["edge"] == 6


def test_format_distribution(samples):
    """Verify format mix: 40 email, 16 chat."""
    formats = [s.format for s in samples]
    assert formats.count("email") == 40
    assert formats.count("chat") == 16


def test_filter_by_format(samples):
    """Filter helper supports format parameter."""
    chats = filter_samples(samples, format="chat")
    emails = filter_samples(samples, format="email")
    assert len(chats) == 16
    assert len(emails) == 40


def test_chat_samples_have_chat_id(samples):
    """All chat samples should have 'chat' in their ID."""
    chats = filter_samples(samples, format="chat")
    for s in chats:
        assert "chat" in s.id, f"Chat sample {s.id} should have 'chat' in ID"


def test_unique_ids(samples):
    """All sample IDs must be unique."""
    ids = [s.id for s in samples]
    assert len(ids) == len(set(ids)), "Duplicate IDs found"


def test_id_naming_convention(samples):
    """IDs should follow pattern: {lang}_{format_or_difficulty}_{NN}.

    Email samples: {lang}_{difficulty}_{NN} (e.g., en_clean_01)
    Chat samples:  {lang}_chat_{NN} (e.g., vi_chat_01)
    """
    for s in samples:
        parts = s.id.split("_")
        assert len(parts) == 3, f"Bad ID format: {s.id}"
        assert parts[0] == s.lang, f"ID/lang mismatch: {s.id}"
        # Either difficulty matches OR it's a chat sample
        assert parts[1] == s.difficulty or parts[1] == "chat", (
            f"ID/format mismatch: {s.id} has difficulty={s.difficulty}, format={s.format}"
        )


def test_text_not_empty(samples):
    for s in samples:
        assert s.text.strip(), f"Empty text in {s.id}"
        assert len(s.text) >= 10, f"Suspiciously short text in {s.id}"


def test_expected_has_missing_fields(samples):
    """`missing_fields` list must always be present."""
    for s in samples:
        assert "missing_fields" in s.expected, f"{s.id} missing 'missing_fields'"
        assert isinstance(s.expected["missing_fields"], list)


def test_clean_emails_have_no_missing_fields(samples):
    """Clean emails should have all required fields populated."""
    clean = filter_samples(samples, difficulty="clean")
    for s in clean:
        # Clean emails: every required field must be non-null in expected
        # (`special_notes` is allowed to be null even in clean)
        required = ["customer_name", "customer_email", "model", "size", "quantity", "deadline"]
        for field in required:
            assert s.expected.get(field) is not None, (
                f"Clean sample {s.id} has null {field} — should be 'partial' instead?"
            )


def test_partial_emails_have_some_missing(samples):
    """Partial emails should have at least one missing field documented."""
    partial = filter_samples(samples, difficulty="partial")
    for s in partial:
        missing = s.expected.get("missing_fields", [])
        # Either missing_fields is non-empty OR there's a special note like size conversion
        has_special = bool(s.expected.get("special_notes"))
        assert missing or has_special, (
            f"Partial sample {s.id} has no missing_fields and no special_notes"
        )


def test_filter_by_lang(samples):
    en = filter_samples(samples, lang="en")
    vi = filter_samples(samples, lang="vi")
    assert len(en) == 28 and len(vi) == 28


def test_filter_by_difficulty(samples):
    edges = filter_samples(samples, difficulty="edge")
    assert len(edges) == 6  # 4 email + 2 chat


def test_filter_combined(samples):
    en_edge = filter_samples(samples, lang="en", difficulty="edge")
    assert len(en_edge) == 3  # 2 email + 1 chat


def test_filter_chat_clean_vi(samples):
    """Triple filter: Vietnamese chat clean."""
    result = filter_samples(samples, lang="vi", difficulty="clean", format="chat")
    assert len(result) == 4  # vi_chat_01..04 are clean
