# Issue #833 — ref repoint read-back — lex-lead cycle 1 (final)

**Verdict: GO**

## Scope

`_run_ref_repoint_pass` (#15 / #294 deferred link) now confirms `MsEnvPartOfSpeechRA` GUID on read-back before bumping `_ref_repoint_writes`. Silent setattr no-ops and failed read-backs emit AFFIXES `Skip` rows with `WRITE_FAILED` detail (and `context._exec_skips` when wired) — parity with #831 late `set_ref_if_null` and #827 adhoc `First*RA`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue833_ref_repoint_readback.py \
  tests/unit/test_issue15_ref_repoint.py -q
```