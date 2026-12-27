# Issue #711 — entry-closure sync exec_skips sink — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bug without an open PR (#22 epic; #305 human-only; #709 on open **#710**). Filed and fixed **P2** **#711** — remaining **#138** visibility gap for LexEntry/allomorph `ApplySyncableProperties` failures when only `context._exec_skips` is wired.

## Diagnosis

**#376** recorded sync failures on the per-call `dropped` list only. **#434** taught create failures to prefer `context._dropped` then `context._exec_skips`; sync reporters did not. Entry closure’s throwaway `dropped=[]` therefore hid sync losses from exec-skips-only harnesses.

## Resolution

- Route `_report_dropped_entry_sync_failure` and `_report_dropped_allomorph_sync_failure` through `_report_entry_closure_create_failure` with `context`.
- Thread `context` from `_walk_lex_entry_closure` and `_walk_entry_allomorphs`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue711_entry_closure_sync_exec_skips.py \
  tests/unit/test_issue376_entry_allomorph_sync_drop.py \
  tests/unit/test_issue434_closure_create_exec_skips.py -q
```

**Verdict: GO** — closes #711.