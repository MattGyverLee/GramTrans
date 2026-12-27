# Issue #609 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22 epic; **#305** human-only).
- **Open exec_skips slices with PR:** **#577**–**#607** on open **#578**–**#608**.
- **Filed and fixed:** **#609** (P2, **#138** never-silent) — `inflection_features_execute_action` called `apply_carrier_b` on closed/complex/open create paths with no dual sink (**#607** on open **#608** covers `gram_categories_execute_action`).

## Diagnosis

After GUID-preserving create and property sync, Carrier B failures on the three `inflection_features_execute_action` exits did not reach `context._exec_skips` when `context._dropped` was unwired — exec-skips-only Move harnesses counted a clean leaf while import residue was missing.

## Resolution

- Add `_report_infl_feature_drop` dual sink (`GrammarCategory.INFLECTION_FEATURES`).
- Add `_stamp_infl_feature_carrier_b` and wrap all three `apply_carrier_b` calls.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue609_infl_features_carrier_exec_skips.py -q
```

**Verdict: GO** — closes **#609**; refs **#138**, **#607**.