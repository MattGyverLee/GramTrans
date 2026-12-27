# Issue #814 — lex-lead cycle 1 (final)

## Verdict: GO

Bounded #138/#134 slice: `_set_ref_if_null` on the late template/compound pass now reports unresolved `StratumRA` / `PartOfSpeechRA` through `_report_late_set_ref_miss` with `context._dropped` → `context._exec_skips` precedence (adhoc compound routes via existing `_report_adhoc_drop`).

## Verification

```
PYTHONPATH=src python3 -m pytest tests/unit/test_issue814_late_set_ref_exec_skips.py tests/unit/test_issue134_med_ref_repair.py -q
```