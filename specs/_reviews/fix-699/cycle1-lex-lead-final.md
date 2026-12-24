# Issue #699 — feature_struct_types LCM ImportError exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22/#305 human-scale).
- **Filed and fixed:** **#699** (P3, **#138** never-silent) — `feature_struct_types_execute_action` still returned `ActionOutcome.failed` on `ImportError` after **#697** sank factory `Create`/`Add` failures (open **#698**). Mirrors `inflection_features_execute_action` import guards (`UNSUPPORTED_LCM_TYPE`).

## Diagnosis

Offline or mismatched LCM builds hit the early `from SIL.LCModel import …` leg before create. Exec-skips-only harnesses saw a failed leaf with no `GrammarCategory.FEATURE_STRUCT_TYPES` skip.

## Resolution

- Generalize the **#697** shell-failure helper to accept `skip_reason`.
- Route `ImportError` through it with `SkipReason.UNSUPPORTED_LCM_TYPE`; preserve `ActionOutcome.failed` when neither `_exec_skips` nor `_dropped` is wired.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue699_feature_struct_types_lcm_import_exec_skips.py tests/unit/test_issue697_feature_struct_types_create_exec_skips.py -q
```

**Verdict: GO** — closes **#699**; refs **#138**, **#697** / **#698**.