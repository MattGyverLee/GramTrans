# Issue #673 — inflection_features Create exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (**#22**/**#305** human; never-silent **#138** train through **#671** on open **#578–#672**).
- **Filed and fixed:** **#673** (P2, **#138**) — `inflection_features_execute_action` re-raised `IFs*Factory.Create` / `_safe_add_to_owner` failures, sibling of **#637** (missing source, open **#638**) and **#669** (gram_categories Create, open **#670**).

## Diagnosis

A failed closed/complex/open feature create or Add-to-owner aborted via `RuntimeError` into `transfer.execute`'s swallowed-exception path. Exec-skips-only harnesses recorded `LeafExecutionFailure` but no category `Skip` on `INFLECTION_FEATURES`.

## Resolution

- On `Create` or `_safe_add_to_owner` failure: optional `DroppedItemRecord` when `_dropped` is wired; `Skip(DEPENDENCY_UNRESOLVED)` when `_exec_skips` is wired; `ActionOutcome.skipped(..., recorded=True)` when either sink is wired.
- When neither sink is wired, preserve fail-loud by re-raising (issue #48 error-text contract).
- Do not run syncable-property copy, value loop, or `apply_carrier_b` after a failed create.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue673_infl_feat_create_exec_skips.py tests/unit/test_issue48_create_guid_errors.py -q
```

**Verdict: GO** — closes **#673**; refs **#138**, **#637**, **#669**.