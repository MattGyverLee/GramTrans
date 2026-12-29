# Issue #904 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bug lacks an open PR (#305/#22 `ready-for-human`). Labeled bugs **#319**/**#456** are `ready-for-human`. Open PRs cover **#892**–**#902**. Filed and selected **P2** **#904**: `_apply_segment_tags` `apply_reference` exception path still wrapped in `_safe` (sibling to closed **#498** `None` path).

## Diagnosis

`texts._safe` turns `apply_reference` exceptions into `None`, so Move could fall back to a Preview `target_item` without `dropped` / `ctx._exec_skips` — never-silent violation on harness Move paths.

## Resolution review

- Replace `_safe` with explicit `try` / `except`: report and `continue`; no stale `target_item` fallback after an exception.
- Clean `None` + missing `target_item` behavior unchanged (**#498**).
- `tests/unit/test_issue904_segment_tag_apply_raises_exec_skips.py` covers exec_skips-only and dropped-collector paths.

## Verdict

**GO** — host-free unit tests sufficient.