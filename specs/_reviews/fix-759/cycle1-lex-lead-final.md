# Issue #759 — UPDATE enrichment child drops exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22/#305 human-scale; **#757** on open **#758**).
- **Filed and fixed:** **#759** (P2, **#138** never-silent) — `_enrich_owned_collections` / `_fill_created_pos_collections` folded `_enrich_one_collection` drops only through `dropped.extend`, so throwaway `dropped=[]` harnesses with `exec_skips` missed per-child enrichment losses. Sibling to **#757** (pass-level UPDATE exceptions) and **#400** (whole-POS unfilled sink).

## Diagnosis

Per-collection enrichment returns `DroppedItemRecord` lists that were appended only when `dropped is not None`. A throwaway empty list is not `None`, so losses never reached `RunReport.extra_skips` even when `context._exec_skips` was wired.

## Resolution

- Add `_absorb_enrichment_drops` with precedence `context._dropped` → `exec_skips` / `context._exec_skips` → local `dropped`.
- Route UPDATE enrichment and created-POS fill through the helper; thread `context` on the leaf-dispatch POS-fill path.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue759_enrichment_drop_exec_skips.py tests/unit/test_issue388_update_drop_sink.py -q
```

**Verdict: GO** — closes **#759**; refs **#138**, **#388**, **#400**, **#757**.