# Issue #434 — entry-closure create exec_skips sink — lex-lead cycle 1 (final)

**Verdict: GO**

## Issue selection

No open **P0/P1** bugs lack an unfixed open PR on `main` (#318/#307 on **#343**; #22 epic; #305 human-only; #378–#432 on open fix PRs). Selected **P2** **#434** — remaining **#138** visibility gap for entry-closure create failures when only `context._exec_skips` is wired.

## Diagnosis

`_walk_lex_entry_closure` / `_walk_entry_allomorphs` use a throwaway `dropped=[]` when `context._dropped` is unset. Failed `ILexSenseFactory.Create` and `create_with_guid` were silent on `main` (#331). Reporting must prefer `context._dropped`, then `context._exec_skips` (with `context._closure_category`), else the explicit `dropped` argument (#432 / #426 pattern).

## Resolution

- `_report_entry_closure_create_failure` + thin sense/allomorph wrappers
- Replace bare `continue` / `return` on create failures with drop-or-skip reporting
- Tests: `test_issue331_closure_create_failures.py` (dropped list) + `test_issue434_closure_create_exec_skips.py`

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue331_closure_create_failures.py \
  tests/unit/test_issue434_closure_create_exec_skips.py -q
```

NOT live-verified (host-free unit tests only).

Closes #434. Supersedes the drop-report-only hunk on open PR #370 by adding the exec_skips sink.