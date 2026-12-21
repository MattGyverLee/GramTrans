# Issue #468 — lex-lead cycle 1 (final)

## Diagnosis

**Issue selection:** No open **P0**/**P1** bug lacks an open PR (**#318**/**#307** on **#343**; **#22** epic). Selected new **P2** **#468** — **`resolve_or_report_category` CREATE→REPORT_DROPPED** only called `references.append_dropped_once`, which no-ops when `dropped` is `None`. Move paths that wire only `context._exec_skips` therefore lost absent-POS analysis category losses from `RunReport.extra_skips` while Preview still planned the analysis (**#138** never-silent slice; sibling to open **#466** `decide_reference` sink).

## Resolution

- Added shared `categories._append_dropped_once_or_exec_skip` (FR-010 + `_exec_skips` dual sink).
- Thread optional `ctx` through `resolve_or_report_category` / `plan_analyses`; route CategoryRA drops with `GrammarCategory.TEXTS`.

## Verification

- `tests/unit/test_issue468_wordform_category_exec_skips.py` (new)
- `tests/unit/test_issue166_wordform_planned_pos_link.py` (regression)

**Verdict: GO** — refs **#468**, **#138**.