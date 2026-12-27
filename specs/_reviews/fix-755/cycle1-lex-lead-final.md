# Issue #755 — lex-lead cycle 1 (final)

## Issue selection

No open P0/P1 bug without an open PR (#22 epic, #305 human-only; **#751**/**#753** on open **#752**/**#754**). Filed and fixed **#755** (P3, **#138** never-silent): entry-closure flexicon sync failures on exec_skips-only harnesses.

## Diagnosis

`_walk_lex_entry_closure` / `_walk_entry_allomorphs` still allocated `dropped=[]` when `context._dropped` was unset, even with `context._exec_skips` wired (unlike Preview #460 and entryref C1 #751). `_report_dropped_*_sync_failure` appended only to that local list; sense/allomorph creates already preferred `exec_skips` via `_report_entry_closure_create_failure` (#434).

## Resolution

- Keep `dropped=None` when only `_exec_skips` is wired.
- Route entry/sense/allomorph sync reporters through `_append_dropped_once_or_exec_skip` with `context`.

## Verification

`tests/unit/test_issue755_closure_sync_exec_skips.py` plus `test_issue374_sense_sync_drop.py`, `test_issue376_entry_allomorph_sync_drop.py`, `test_issue434_closure_create_exec_skips.py`.

**Verdict: GO** — closes #755.