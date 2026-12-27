# Issue #607 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22 epic; **#305** human-only).
- **Open exec_skips slices with PR:** **#577**–**#605** on open **#578**–**#606**.
- **Filed and fixed:** **#607** (P2, **#138** never-silent) — `gram_categories_execute_action` called `apply_carrier_b` with no dual sink on the primary POS create path (closure-only fix lives in **#591** on open **#592**).

## Diagnosis

After GUID-preserving create and `ApplySyncableProperties`, Carrier B failures on `gram_categories_execute_action` did not reach `context._exec_skips` when `context._dropped` was unwired — exec-skips-only Move harnesses counted a clean leaf while import residue was missing.

## Resolution

- Add `_report_gram_category_drop` dual sink (`GrammarCategory.GRAM_CATEGORIES`).
- Wrap `apply_carrier_b` and report `field_name="ImportResidue"` on failure.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue607_gram_categories_carrier_exec_skips.py -q
```

**Verdict: GO** — closes **#607**; refs **#138**, **#591**.