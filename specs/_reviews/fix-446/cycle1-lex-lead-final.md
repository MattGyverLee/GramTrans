# Issue #446 — lex-lead cycle 1 (final)

## Issue selection

No open P0/P1 bug without an open PR (#22 epic, #305 human-only, #318/#307 on #343). Selected **#446** (P2, bounded never-silent sink) filed this run.

## Diagnosis

`owned._copy_one_owned_child` reported create and sync-property failures only through `_append_dropped(dropped, ...)`. Harnesses wiring `context._exec_skips` without `context._dropped` never saw those losses on `RunReport.extra_skips`. Entry closure’s throwaway `dropped=[]` collected records that were never promoted unless wired to `_dropped` or `_exec_skips` (#434 fixed categories-layer sense/allomorph creates; owned-child create/sync did not).

## Resolution

- Added `_report_owned_drop` / `_skip_category_for_owned` mirroring #434’s `context._dropped` → `context._exec_skips` → local list precedence.
- Routed `_copy_one_owned_child` create and sync `except` paths through `_report_owned_drop`.

## Verification

- `tests/unit/test_issue446_owned_child_exec_skips.py` (create failure, sync failure, wired `_dropped` regression)

**Verdict: GO** — closes #446.