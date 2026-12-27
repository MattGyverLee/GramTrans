# Issue #719 — appendix absent exec_skips sink — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bug without an open PR (#22 epic; #305 human-only; **#711**/**#713**/**#715**/**#717** on open **#712**/**#714**/**#716**/**#718**). Filed and fixed **P2** **#719** — **#138** visibility gap for absent `AppendixesRC` REPORT_DROPPED rows when entry closure uses throwaway `dropped=[]` but only `context._exec_skips` is wired (sibling to merged **#432** Add-failure path).

## Diagnosis

`_resolve_sense_appendixes` recorded missing target appendixes with `_append_dropped_once(dropped, ...)` only. `_walk_lex_entry_closure` substitutes throwaway `dropped=[]` when `context._dropped` is unset, so exec-skips-only harnesses never saw those losses on `RunReport.extra_skips`.

## Resolution

- Route absent-appendix `DroppedItemRecord`s through `_report_entry_closure_create_failure` with `context` (same precedence as **#432** / **#711**).

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue719_appendix_exec_skips.py \
  tests/unit/test_issue432_sense_list_exec_skips.py \
  tests/unit/test_cycle16c_sense_scope_gaps.py::test_42b_appendix_genuine_absence_keeps_the_absent_wording -q
```

**Verdict: GO** — closes #719.