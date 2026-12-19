# Issue #452 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bug without an in-flight PR (#318/#307 on open **#343**; **#22** epic; **#305** human-only). Filed and fixed new **P2** **#452** — Preview `plan_owned_object_decisions` cyclic owned-object guard silent when `context._dropped` is absent but `context._exec_skips` is wired; sibling to open **#448** Move `walk_owned_children` cyclic slice.

## Diagnosis

`plan_owned_object_decisions` mirrored Move's cyclic `_VISITED_KEY` guard but still called `_append_dropped(dropped, …)` only. Host-free Preview/Move harnesses that wire `context._exec_skips` without `_dropped` therefore lost cyclic owned-object reports from `RunReport.extra_skips` even though the write-path walk is addressed in **#448**.

## Resolution

- Added `_report_owned_plan_drop` / `_skip_category_for_owned_plan` — `context._dropped` → `context._exec_skips` → local list precedence.
- Routed the Preview cyclic guard through `_report_owned_plan_drop` (Move walk left to **#448** to avoid duplicate diff).

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue452_plan_owned_cyclic_exec_skips.py -q
```

**Verdict: GO** — closes **#452**; refs **#138**, **#448**.