# Issue #717 — VirtualOrdering exec_skips sink — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bug without an open PR (#22 epic; #305 human-only; **#711**/**#713**/**#715** on open **#712**/**#714**/**#716**). Filed and fixed **P2** **#717** — remaining **#138** visibility gap for **#310** VirtualOrdering DROP_REPORTED rows when entry/sense closure uses throwaway `dropped=[]` but only `context._exec_skips` is wired.

## Diagnosis

`report_dropped_virtual_orderings` appended only to the closure-local `dropped` list. `_walk_lex_entry_closure` materializes `dropped=[]` when `context._dropped` is unset, so harnesses with only `_exec_skips` wired never received VirtualOrdering losses on the run report.

## Resolution

- Add `_report_virtual_ordering_drop` with precedence `context._dropped` → `context._exec_skips` → local `dropped` (same shape as **#460** / owned-object plan guard).
- Route each VirtualOrdering `DroppedItemRecord` through that helper.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue717_virtual_ordering_exec_skips.py \
  tests/unit/test_issue310_virtual_ordering_drop.py -q
```

**Verdict: GO** — closes #717.