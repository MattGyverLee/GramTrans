# Issue #715 — entry-closure EntryRefsOS exec_skips sink — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bug without an open PR (#22 epic; #305 human-only; **#711**/**#713** on open **#712**/**#714**). Filed and fixed **P2** **#715** — remaining **#138** visibility gap for out-of-closure `EntryRefsOS` drops when entry closure uses throwaway `dropped=[]` but only `context._exec_skips` is wired.

## Diagnosis

**#426** covered `_report_dropped_entry_refs(..., None, ctx)`. Move path `_walk_lex_entry_closure` still materializes `dropped=[]` when `context._dropped` is unset, and `_report_entry_ref_drop` preferred that local list over `context._exec_skips`, so drops were recorded on a list discarded at return.

## Resolution

- Route `_report_entry_ref_drop` through `_report_entry_closure_create_failure` (same precedence as **#711**/**#713**).
- Remove accidental duplicate `_report_entry_ref_drop` definition on merge.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue715_entryref_closure_exec_skips.py \
  tests/unit/test_issue426_entryref_exec_skips.py -q
```

**Verdict: GO** — closes #715.