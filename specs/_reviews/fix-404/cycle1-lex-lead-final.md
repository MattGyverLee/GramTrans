# Issue #404 — sense picture exec_skips sink — lex-lead cycle 1 (final)

## Issue selection

No open **P0** bugs. Open **P1** without a PR: **#318** / **#307** (covered by open **#343**), **#305** and **#22** (ready-for-human). Selected filed **#404** (P2 **#138** never-silent sink slice) — `Lib/pictures.py` picture `DroppedItemRecord` reporting when `dropped` is unwired but `context._exec_skips` is wired.

No open PR covered this site (distinct from **#352** sub-sense `pictures` ImportError drops on **#353**).

## Diagnosis

Feature 029 reports every picture/asset failure via `_report_picture_dropped` → `_append_dropped`, which no-opped when `dropped is None`. Harnesses and older callers that wire only `_exec_skips` therefore lost picture losses from `RunReport.extra_skips`, matching the **#138** Preview/Move visibility gap documented for MSA/POS/phon-rule sites.

## Resolution

- Teach `_append_dropped` to append one `Skip(DEPENDENCY_UNRESOLVED)` on `ctx._exec_skips` when `dropped` is absent (closure category from `ctx._closure_category`, default `STEMS`).
- Thread `ctx` through `_report_picture_dropped` (already available at all call sites).

## Verification

- `tests/unit/test_issue404_picture_exec_skips.py` (new)

**Verdict: GO** — refs #404, #138.