# Issue #601 — variant_types Carrier B exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22/#305 human-scale; phonology/affix Carrier B train **#577–#599** on open **#578–#600**).
- **Filed and fixed:** **#601** (P3, **#138** never-silent) — `variant_types_execute_action` had no dual sink around `apply_carrier_b`.

## Diagnosis

After GUID-preserving create, multistring copy, and optional gloss scalars, Carrier B failures were not reported on `context._exec_skips` when `context._dropped` was unwired (same defect class as **#597** on slots and **#571** on adhoc rules).

## Resolution

- Add `_report_entry_type_carrier_drop` / `_stamp_entry_type_carrier_b` and use them at both demoted-parent and normal exit paths in `variant_types_execute_action`.
- On `apply_carrier_b` raise, report `field_name="ImportResidue"` on `GrammarCategory.VARIANT_TYPES`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue601_variant_type_carrier_exec_skips.py -q
```

**Verdict: GO** — closes **#601**; refs **#138**, **#597**.