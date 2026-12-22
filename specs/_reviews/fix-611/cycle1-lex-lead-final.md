# Issue #611 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22 epic; **#305** human-only).
- **Open exec_skips slices with PR:** **#577**–**#609** on open **#578**–**#610**.
- **Filed and fixed:** **#611** (P2, **#138** never-silent) — leaf `inflection_classes_execute_action` had no dual sink for sync or Carrier B (**#593** covers closure `_sync_inflection_class_properties` on open **#594**).

## Diagnosis

After GUID-preserving create, property sync and `apply_carrier_b` did not reach `context._exec_skips` when `context._dropped` was unwired — exec-skips-only Move harnesses missed the failure while the class could exist without full properties or import residue.

## Resolution

- Add `_report_inflection_class_drop` dual sink (`GrammarCategory.INFLECTION_CLASSES`, owner `MoInflClass`).
- Wrap sync and Carrier B in try/except that reports `SyncableProperties` / `ImportResidue` respectively.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue611_infl_classes_carrier_exec_skips.py -q
```

**Verdict: GO** — closes **#611**; refs **#138**, **#593**, **#609**.