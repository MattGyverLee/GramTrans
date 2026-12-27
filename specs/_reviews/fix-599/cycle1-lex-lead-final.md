# Issue #599 — stem_names owner POS exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (phonology/affix Carrier B train **#577–#597** on open **#578–#598**).
- **Filed and fixed:** **#599** (P2, **#138** / T033) — `stem_names_execute_action` skipped on unresolved owner POS without `_report_owner_pos_unresolved`, unlike sibling POS-owned leaves.

## Diagnosis

T033 added `_report_owner_pos_unresolved` to four execute sites; `stem_names_execute_action` still returned `ActionOutcome.skipped` only, so exec-skips-only harnesses saw no `Skip` on `STEM_NAMES`.

## Resolution

- On missing target owner POS, call `_report_owner_pos_unresolved` with `GrammarCategory.STEM_NAMES` and align the skipped outcome message with inflection classes / slots.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue599_stem_names_owner_exec_skips.py \
  tests/unit/test_issue68_action_outcomes.py::test_stem_names_missing_owner_pos_is_skipped -q
```

**Verdict: GO** — closes **#599**; refs **#138**, T033.