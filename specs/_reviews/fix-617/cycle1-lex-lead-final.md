# Issue #617 — exception_features missing ExceptionFeaturesOC exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (**#22**/**#305** human; never-silent **#138** train **#577–#615** on open **#578–#616**).
- **Filed and fixed:** **#617** (P2, **#138** / T033) — `exception_features_execute_action` skipped when `ExceptionFeaturesOC` is absent on the resolved target POS without appending to `context._exec_skips`, unlike Add failures (**#382**) and sibling slices **#613**/**#615** (open PRs).

## Diagnosis

After owner POS and target value resolution, a missing `ExceptionFeaturesOC` attribute returned `ActionOutcome.skipped` only. Exec-skips-only harnesses saw no `Skip` on `EXCEPTION_FEATURES` while transfer still counted the leaf as skipped.

## Resolution

- When `ExceptionFeaturesOC` is unavailable, append one `Skip(DEPENDENCY_UNRESOLVED)` on `GrammarCategory.EXCEPTION_FEATURES` with the planned compound `source_guid`.
- Set `recorded=True` on the skipped outcome when `_exec_skips` is wired.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue617_exception_features_oc_exec_skips.py \
  tests/unit/test_categories_exception_features.py -q
```

**Verdict: GO** — closes **#617**; refs **#138**, **#382**, **#613**, **#615**.