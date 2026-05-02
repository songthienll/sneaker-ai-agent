# Order Sample Emails

Hand-crafted dataset for testing and evaluating the Order Agent.

## Files

| File | Format | Purpose |
|---|---|---|
| `emails.jsonl` | JSON Lines | Eval dataset with ground truth — 40 emails |
| `emails_demo.txt` | Plain text | Curated demo examples for manual testing |

## Distribution

**40 emails total**, designed for realistic factory mix:

| Lang × Difficulty | Clean | Partial | Edge | Total |
|---|---|---|---|---|
| English | 12 | 6 | 2 | 20 |
| Vietnamese | 12 | 6 | 2 | 20 |
| **Total** | **24 (60%)** | **12 (30%)** | **4 (10%)** | **40** |

### Difficulty levels

- **Clean** — All fields explicitly stated, typical "by-the-book" order
- **Partial** — Some fields missing, requires `missing_fields` handling
- **Edge** — Tricky cases: size conversion, non-orders, multi-orders, relative dates without context

## JSONL Schema

```jsonc
{
  "id": "en_clean_01",                    // Unique ID for tracking
  "lang": "en",                            // "en" or "vi"
  "difficulty": "clean",                   // clean | partial | edge
  "text": "Hi team, I'd like to order...", // The actual email body
  "expected": {                            // Ground truth for eval
    "customer_name": "John Anderson",
    "customer_email": "john.anderson@gmail.com",
    "model": "Air Max 90",
    "color": "white",
    "size": 42,
    "quantity": 2,
    "deadline": "2026-06-15",
    "special_notes": null,
    "missing_fields": []
  }
}
```

## Why hand-crafted (not LLM-generated)?

1. **Idiomatic Vietnamese** — Auto-generated VN often sounds translated. Hand-written
   uses real ordering style ("đặt giúp em", "shop ơi", structured email format Vietnamese
   companies actually use).

2. **Designed edge cases** — Each edge case stress-tests a specific failure mode:
   - `*_partial_04`: US/UK size → EU conversion
   - `*_partial_06`: Reorder reference (no model name)
   - `*_edge_01`: Non-order inquiry (should set low confidence)
   - `*_edge_02`: Multiple orders in one email

3. **Reproducible benchmarks** — Same dataset → fair comparison when swapping
   models (Llama 3.3 vs Qwen vs Gemini).

## Using the JSONL for evaluation

See `scripts/eval_order.py` (Option C). Quick preview:

```python
import json

with open("data/order_samples/emails.jsonl") as f:
    test_set = [json.loads(line) for line in f]

# Per-difficulty accuracy
for difficulty in ["clean", "partial", "edge"]:
    subset = [e for e in test_set if e["difficulty"] == difficulty]
    # ... run agent on each, compare to expected, compute field-level accuracy
```

## Adding more emails

Manual is fine for <50 examples. For 100+, consider:
- Using a strong model (Claude Opus, GPT-5) to generate, then **manually review**
- Crawling real e-commerce reviews/inquiries (with consent for the dataset)
- Synthetic augmentation: take clean examples, randomly drop fields → partial cases
