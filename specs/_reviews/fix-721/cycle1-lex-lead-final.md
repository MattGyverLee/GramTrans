# Issue #721 — thesaurus REPORT_DROPPED exec_skips sink — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bug without an open PR (#22 epic; #305 human-only; **#711**/**#713**/**#715**/**#717**/**#719** on open **#712**/**#714**/**#716**/**#718**/**#720**). Filed and fixed **P2** **#721** — **#138** visibility gap for `ThesaurusItemsRC` owning-list REPORT_DROPPED rows when entry closure uses throwaway `dropped=[]` but only `context._exec_skips` is wired (sibling to open **#719** / merged **#432** appendix path).

## Diagnosis

`_references._thesaurus_drop` recorded unresolvable thesaurus items with `append_dropped_once(dropped, ...)` only. `_walk_lex_entry_closure` substitutes throwaway `dropped=[]` when `context._dropped` is unset, so exec-skips-only harnesses never saw those losses on `RunReport.extra_skips`.

## Resolution

- Forward `context` from `_resolve_sense_thesaurus_items` into `resolve_thesaurus_item` (and `decide_reference` on the success path).
- Route `_thesaurus_drop` `DroppedItemRecord`s through `_report_entry_closure_create_failure` with `context` (same precedence as **#719** / **#432**).

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue721_thesaurus_exec_skips.py \
  tests/unit/test_cycle16c_sense_scope_gaps.py::test_B_nolist_drops_never_raises \
  tests/unit/test_cycle16c_sense_scope_gaps.py::test_B_nomirror_drops_never_raises -q
```

**Verdict: GO** — closes #721.