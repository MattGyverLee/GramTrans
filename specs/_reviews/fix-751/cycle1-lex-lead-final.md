# Issue #751 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

No open **P0/P1** bug lacked an in-flight PR (#22/#305 human; #318/#307 on open #343). Eligible labeled P2 bugs (#319, #456) are **ready-for-human** or infra. Filed and fixed new **P2** **#751** — Move C1 `_run_entryref_create_pass` throwaway `dropped=[]` hid `_merge_entryref_value_fields` losses from `context._exec_skips` (sibling to **#462** Preview update plan).

## Diagnosis

`_plan_entryref_update_decisions` already keeps `dropped=None` when only `_exec_skips` is wired (#462). `_run_entryref_create_pass` still materialized `dropped=[]` and did not pass `context` into `_merge_entryref_value_fields`, so `_append_dropped_once_or_exec_skip` always appended to the throwaway list.

## Resolution

- Initialize `dropped` like #462: no throwaway list when `_exec_skips` is wired.
- Pass `context=context` into both INV-1 and CREATE `_merge_entryref_value_fields` calls.

## Tests

`PYTHONPATH=src python3 -m pytest tests/unit/test_issue751_entryref_create_merge_exec_skips.py -q`

## Verdict

**GO** — bounded never-silent visibility fix; host-free unit test pins the regression.