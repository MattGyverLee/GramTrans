# Issue #831 — late set_ref_if_null read-back — lex-lead cycle 1 (final)

**Verdict: GO**

## Scope

`_set_ref_if_null` (`StratumRA`, `PartOfSpeechRA` on #134 late template/compound repair) now confirms the assigned reference GUID on read-back before returning `1`. Silent no-ops and failed read-backs report via `_report_late_set_ref_miss` with `WRITE_FAILED` detail — same never-silent pattern as #827 on adhoc `First*RA` and #825 on `RestOf*RS` Insert. #814 slice only covered unresolved pool members, not post-assign validation.

## Checks

- Bounded change: single helper used only by `_repair_template_and_rule_refs`.
- Does not alter insert-only slot / RestOf repair logic.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue831_late_set_ref_readback.py \
  tests/unit/test_issue814_late_set_ref_exec_skips.py \
  tests/unit/test_issue134_med_ref_repair.py -q
```