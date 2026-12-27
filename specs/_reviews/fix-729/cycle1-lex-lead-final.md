# Issue #729 — lex-lead cycle 1 (final)

## Issue selection

No open P0/P1 bug without an open PR (#22 epic, #305 human-only). **#727** on open **#728**; **#725** on open **#726**. Filed and fixed **#729** (P2, bounded never-silent sink) this run.

## Diagnosis

`owned._report_owned_drop` checked the closure-local `dropped` argument before `context._dropped` or `context._exec_skips`. Entry closure passes throwaway `dropped=[]` when `_exec_skips` is wired, so Move harnesses never saw owned-child create/sync failures that **#446** intended to surface via `_report_owned_drop`.

## Resolution

- Reordered `_report_owned_drop` to `context._dropped` → `context._exec_skips` → local `dropped` (same precedence as **#727** `_append_owned_drop`).

## Verification

- `tests/unit/test_issue729_report_owned_drop_exec_skips.py` (direct helper + `walk_owned_children` throwaway list regression)
- Existing `tests/unit/test_issue446_owned_child_exec_skips.py` unchanged (`dropped=None` path)

**Verdict: GO** — closes #729.