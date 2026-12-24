# Issue #713 — entry-closure sense sync exec_skips sink — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bug without an open PR (#22 epic; #305 human-only; **#711** on open **#712**). Filed and fixed **P2** **#713** — remaining **#138** visibility gap for LexSense `ApplySyncableProperties` failures when only `context._exec_skips` is wired.

## Diagnosis

**#374** recorded sense sync failures on the per-call `dropped` list only. **#711** extended the create/sync reporters for LexEntry and allomorphs to prefer `context._dropped` then `context._exec_skips`; `_report_dropped_sense_sync_failure` did not. Entry closure’s throwaway `dropped=[]` therefore hid sense sync losses from exec-skips-only harnesses.

## Resolution

- Route `_report_dropped_sense_sync_failure` through `_report_entry_closure_create_failure` with `context`.
- Thread `context` from the sense sync `except` in `_walk_lex_entry_closure`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue713_sense_sync_exec_skips.py \
  tests/unit/test_issue374_sense_sync_drop.py \
  tests/unit/test_issue434_closure_create_exec_skips.py -q
```

**Verdict: GO** — closes #713.