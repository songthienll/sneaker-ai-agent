"""
Dataset loading and validation helpers for the order_samples JSONL.

Centralizing this here so:
- eval_order.py doesn't reimplement parsing
- Demo scripts can load examples by ID
- Tests can verify dataset integrity
"""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

DEFAULT_PATH = Path("data/order_samples/messages.jsonl")

Difficulty = Literal["clean", "partial", "edge"]
Lang = Literal["en", "vi"]
Format = Literal["email", "chat"]


@dataclass
class OrderSample:
    """One labeled message for evaluation."""

    id: str
    lang: Lang
    difficulty: Difficulty
    text: str
    expected: dict[str, Any]  # Ground truth, matches OrderInfo schema
    format: Format = "email"  # default for backward compat with old samples

    @property
    def is_non_order(self) -> bool:
        """Edge cases marked low_confidence_expected — should NOT extract anything."""
        return self.expected.get("_note") == "low_confidence_expected"


def load_samples(path: Path | str = DEFAULT_PATH) -> list[OrderSample]:
    """Parse JSONL into a list of OrderSample. Validates required fields."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Sample dataset not found: {p}")

    samples: list[OrderSample] = []
    with p.open(encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as e:
                raise ValueError(f"Invalid JSON at line {line_no}: {e}") from e

            for required in ("id", "lang", "difficulty", "text", "expected"):
                if required not in obj:
                    raise ValueError(f"Line {line_no} missing field: {required}")

            samples.append(
                OrderSample(
                    id=obj["id"],
                    lang=obj["lang"],
                    difficulty=obj["difficulty"],
                    text=obj["text"],
                    expected=obj["expected"],
                    format=obj.get("format", "email"),  # default email for backward compat
                )
            )

    return samples


def filter_samples(
    samples: list[OrderSample],
    *,
    lang: Lang | None = None,
    difficulty: Difficulty | None = None,
    format: Format | None = None,
) -> list[OrderSample]:
    """Subset the dataset by lang, difficulty, and/or format."""
    out = samples
    if lang:
        out = [s for s in out if s.lang == lang]
    if difficulty:
        out = [s for s in out if s.difficulty == difficulty]
    if format:
        out = [s for s in out if s.format == format]
    return out


def dataset_stats(samples: list[OrderSample]) -> dict[str, Any]:
    """Quick summary — useful for printing in eval reports."""
    return {
        "total": len(samples),
        "by_lang": dict(Counter(s.lang for s in samples)),
        "by_difficulty": dict(Counter(s.difficulty for s in samples)),
        "by_lang_difficulty": {
            f"{lang}_{diff}": count
            for (lang, diff), count in Counter(
                (s.lang, s.difficulty) for s in samples
            ).items()
        },
    }


if __name__ == "__main__":
    # Quick sanity check: python -m scripts.load_samples
    samples = load_samples()
    stats = dataset_stats(samples)
    print(json.dumps(stats, indent=2))
