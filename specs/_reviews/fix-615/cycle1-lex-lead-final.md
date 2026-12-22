# Issue #615 — exception_features unresolved feature value exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (**#22**/**#305** human; exec_skips train **#577–#613** on open **#578–#614**).
- **Filed and fixed:** **#615** (P2, **#138** / T033) — `exception_features_execute_action` skipped on missing target `IFsSymFeatVal` without appending to `_exec_skips`, unlike `_try_add_exception_features_oc_member` Add failures (**#382**) and unlike unresolved owner POS (**#613**, open PR).

## Diagnosis

After resolving the target POS, a GUID scan of `MsFeatureSystemOA.FeaturesOC`/`ValuesOC` that finds no `val_guid` returned `ActionOutcome.skipped` only. Exec-skips-only Move harnesses therefore treated the productivity-restriction link as a clean skip with no run-report entry.

## Resolution

- On `target_val is None`, append `Skip(DEPENDENCY_UNRESOLVED)` on `EXCEPTION_FEATURES` with the compound `source_guid`.
- Set `recorded=True` on the skipped outcome when `_exec_skips` is wired.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue615_exception_features_value_exec_skips.py \
  tests/unit/test_categories_exception_features.py -q
```

**Verdict: GO** — closes **#615**; refs **#138**, **#613**.