# Issue #613 — exception_features owner POS exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (**#22**/**#305** human; phonology/affix Carrier B train **#577–#611** on open **#578–#612**).
- **Filed and fixed:** **#613** (P2, **#138** / T033) — `exception_features_execute_action` skipped on unresolved owner POS without `_report_owner_pos_unresolved`, unlike `pos_inflectable_feats_execute_action` and sibling POS-owned leaves (**#599** stem names, open **#600**).

## Diagnosis

T033 added `_report_owner_pos_unresolved` to several execute sites; `exception_features_execute_action` still returned `ActionOutcome.skipped` only when `_target_pos_for_source_guid` missed, so exec-skips-only harnesses saw no `Skip` on `EXCEPTION_FEATURES`.

## Resolution

- On missing target owner POS, call `_report_owner_pos_unresolved` with `GrammarCategory.EXCEPTION_FEATURES` and the planned compound `source_guid`.
- Align skipped outcome `recorded=` with inflection classes / stem names.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue613_exception_features_owner_exec_skips.py \
  tests/unit/test_categories_exception_features.py -q
```

**Verdict: GO** — closes **#613**; refs **#138**, T033.