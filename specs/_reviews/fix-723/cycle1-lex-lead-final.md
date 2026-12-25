# Issue #723 — `_call_apply_reference` exec_skips sink — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bug without an open PR (#22 epic; #305 human-only; **#711**–**#721** on open **#712**–**#722**). Filed and fixed **P2** **#723** — **#138** visibility gap for LexEntry/LexSense reference-field `apply_reference` failures when entry closure uses throwaway `dropped=[]` but only `context._exec_skips` is wired (parallel to closed **#448** for `owned._apply_child_refs`).

## Diagnosis

`categories._call_apply_reference` recorded every failure via `_append_dropped_once(dropped, ...)` only. `_walk_lex_entry_closure` substitutes throwaway `dropped=[]` when `context._dropped` is unset, so exec-skips-only harnesses never saw those losses on `RunReport.extra_skips`.

## Resolution

- Thread optional `context` through `_apply_reference_fields` and `_call_apply_reference`.
- Route failure `DroppedItemRecord`s through `_report_ref_collection_add_drop` (same precedence as **#448**).
- Pass `context` from Move closure call sites (entry/sense/allomorph/entryref create paths and thesaurus apply).

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue723_call_apply_exec_skips.py \
  tests/unit/test_issue325_apply_child_refs.py \
  tests/unit/test_issue132_ref_collection_add.py -q
```

**Verdict: GO** — closes #723.