# Issue #906 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bugs without an open PR (#305/#22 `ready-for-human`). Labeled open bugs **#319**/**#456** are `ready-for-human`; **#892**–**#904** have open fix PRs. Filed and selected **P2** **#906**: `wordforms.plan_alignment` swallowed `GetAnalyses` exceptions via `texts._safe`, planning empty alignment with no `exec_skips` sink (#138 never-silent; sibling to #506 plan-time enumeration).

## Diagnosis

On live segments (no offline `analyses_rs` fallback), a raised `GetAnalyses` became `[]` tokens. Preview/Move with wired `context._exec_skips` and `dropped=None` therefore omitted the read failure while downstream apply treated the segment as having no alignment tokens.

## Resolution

- Replace `_safe` with explicit try/except; keep the existing `analyses_rs` fallback when primary read fails.
- Report only when both paths yield no tokens (`_report_texts_drop`, `GrammarCategory.TEXTS`).
- `tests/unit/test_issue906_plan_alignment_exec_skips.py` (3 cases).

## Verdict

**GO** — host-free unit tests sufficient.