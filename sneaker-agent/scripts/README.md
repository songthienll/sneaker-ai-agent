# Evaluation Scripts

End-to-end evaluation suite for the Order Agent and QC Agent.

## Files

| File | Purpose |
|---|---|
| `metrics.py` | Field-level precision/recall/F1 logic (the math) |
| `report_format.py` | Markdown formatters for both agents |
| `load_samples.py` | Loader for order email JSONL dataset |
| `eval_order.py` | **Order Agent eval** — runs against 40-email JSONL |
| `eval_qc.py` | **QC Agent eval** — runs against annotated images |
| `eval_results/` | Output directory (JSON + Markdown reports) |

## Order Agent Eval

Ready to run as soon as `GROQ_API_KEY` is set.

```bash
# Full eval — 40 samples, ~2 minutes
python -m scripts.eval_order

# Quick smoke test — 5 samples
python -m scripts.eval_order --limit 5

# Vietnamese only
python -m scripts.eval_order --lang vi

# Only edge cases
python -m scripts.eval_order --difficulty edge

# Combine: hardest English samples
python -m scripts.eval_order --lang en --difficulty edge
```

### What it does

For each email in `data/order_samples/emails.jsonl`:
1. Calls Order Agent's `_call_order_model(text)` → gets dict
2. Validates via `OrderInfo` Pydantic schema (same as production path)
3. Compares each field against ground truth via field-aware equality:
   - `size`, `quantity`: exact int match
   - `customer_email`: case-insensitive, stripped
   - `deadline`: exact ISO date string
   - `special_notes`: lenient (presence vs absence — paraphrasing OK)
   - Others: normalized string match (lowercase + whitespace collapse)
4. Aggregates per-field TP/FP/FN/TN → precision/recall/F1
5. Writes `order_eval_<timestamp>.json` + `.md`

### Output example

After running, you'll find `scripts/eval_results/order_eval_latest.md` containing:

```markdown
# Order Agent — Evaluation Report

**Model:** `llama-3.3-70b-versatile` via groq
**Dataset:** 40 hand-crafted emails (50/50 EN/VN, 60/30/10 clean/partial/edge)

## Summary
- Macro F1: 0.876
- Successful extractions: 38/40 (95.0%)
- Avg latency: 612ms (p95: 1100ms)
...
```

This is what gets pasted into your CV / LinkedIn / project README.

## QC Agent Eval

Requires images + annotations to be set up first.

### Setup (one-time)

1. **Place images** under `data/qc_samples/`:
   ```
   data/qc_samples/
   ├── good/
   │   ├── shoe_001.jpg
   │   ├── shoe_002.jpg
   │   └── ...
   └── defective/
       ├── scratch/
       │   ├── shoe_010.jpg
       │   └── ...
       ├── stitching_defect/
       ├── sole_damage/
       └── glue_residue/
   ```

   **Recommended dataset size**: 30–80 images. Sources:
   - [Roboflow Universe](https://universe.roboflow.com) — search "shoe defect"
   - E-commerce reviews — screenshot defective products from negative reviews
   - Synthetic — augment clean images with PIL.Image (draw scratches)

2. **Create annotations file** at `data/qc_samples/annotations/annotations.jsonl`:

   ```json
   {"image_path": "good/shoe_001.jpg", "is_defective": false, "expected_recommendation": "pass", "expected_severity": null, "expected_defect_types": []}
   {"image_path": "defective/scratch/shoe_010.jpg", "is_defective": true, "expected_recommendation": "rework", "expected_severity": "medium", "expected_defect_types": ["scratch"]}
   ```

   See `data/qc_samples/annotations/SCHEMA.json` for full schema.

### Run

```bash
# Full eval
python -m scripts.eval_qc

# Quick smoke test
python -m scripts.eval_qc --limit 5

# Custom paths
python -m scripts.eval_qc --images path/to/images --annotations path/to/file.jsonl
```

### Metrics computed

- **Binary defect detection** — precision, recall, F1 (defective vs not)
- **Recommendation accuracy** — pass / rework / reject agreement
- **Per-defect-type metrics** — when defective, did the model identify the right defect type?

## Cost estimates (free tier)

| Eval | Calls | Free tier impact |
|---|---|---|
| `eval_order` (full) | 40 | ~4% of Groq daily quota |
| `eval_order --limit 10` | 10 | <1% |
| `eval_qc` (50 images) | 50 | ~3% of Gemini daily quota |

Run multiple times throughout development without worrying about cost.

## Reproducibility

Every report includes:
- Model name + provider
- Dataset size + composition
- Timestamp
- Token counts (for cost transparency)
- The reproduction command

This makes results comparable across runs and across model swaps.

## Adding to README

After your first successful eval run:

```bash
# Copy the latest Markdown into the main README
cat scripts/eval_results/order_eval_latest.md >> README.md
```

Or extract just the summary table and embed it in a "Performance" section.
