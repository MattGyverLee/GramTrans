# Issue #701 — phon_feat_types LCM ImportError exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22/#305 human-scale).
- **Filed and fixed:** **#701** (P3, **#138** never-silent) — `phon_feat_types_execute_action` still returned `ActionOutcome.failed` on `ImportError` after **#695** sank factory `Create`/`Add` failures (open **#696**). Mirrors `feature_struct_types_execute_action` import guards (**#699** / open **#700**).

## Diagnosis

Offline or mismatched LCM builds hit the early `from SIL.LCModel import …` leg before create. Exec-skips-only harnesses saw a failed leaf with no `GrammarCategory.PHON_FEAT_TYPES` skip.

## Resolution

- Generalize the **#695** shell-failure helper to accept `skip_reason`.
- Route `ImportError` through it with `SkipReason.UNSUPPORTED_LCM_TYPE`; preserve `ActionOutcome.failed` when neither `_exec_skips` nor `_dropped` is wired.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue701_phon_feat_types_lcm_import_exec_skips.py tests/unit/test_issue695_phon_feat_types_create_exec_skips.py -q
```

**Verdict: GO** — closes **#701**; refs **#138**, **#695** / **#696**.