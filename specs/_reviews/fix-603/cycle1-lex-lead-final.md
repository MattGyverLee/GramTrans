# Issue #603 — complex_form_types Carrier B exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22/#305 human-scale; phonology/affix Carrier B train **#577–#601** on open **#578–#602**).
- **Filed and fixed:** **#603** (P3, **#138** never-silent) — `complex_form_types_execute_action` had no dual sink around `apply_carrier_b` (sibling of **#601**).

## Diagnosis

After GUID-preserving create, multistring copy, and gloss copy on the normal path, Carrier B failures were not reported on `context._exec_skips` when `context._dropped` was unwired. Reuses `_stamp_entry_type_carrier_b` introduced for **#601**.

## Resolution

- Wire `_stamp_entry_type_carrier_b` at demoted-parent and normal exit paths in `complex_form_types_execute_action`.
- On `apply_carrier_b` raise, report `field_name="ImportResidue"` on `GrammarCategory.COMPLEX_FORM_TYPES`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue603_complex_form_type_carrier_exec_skips.py -q
```

**Verdict: GO** — closes **#603**; refs **#138**, **#601**.