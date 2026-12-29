# Issue #912 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bugs without an open PR (#305/#22 `ready-for-human`; **#319**/**#456** human-only). **#892**–**#910** have open fix PRs. Filed and selected **P2** **#912**: `wordforms._analysis_fp_index` swallowed `WfiAnalyses.GetAll(wordform)` via `texts._safe`, leaving the structural dedup index empty with no `exec_skips` sink (#138 never-silent; sibling to **#908**/**#910** analysis-scoped `GetAll` reads).

## Diagnosis

On live target wordforms (no duck `analyses` list), a raised `GetAll` became `[]` existing analyses. `apply_analyses` then fingerprint-matched against an empty index — cross-run idempotent dedup was blind — while Preview/Move with wired `context._exec_skips` and `dropped=None` recorded nothing.

## Resolution

- Replace `_safe` with explicit try/except; fall back to `wordform.analyses` when present (offline fakes).
- Report only when both paths yield no analyses (`_report_texts_drop`, `GrammarCategory.TEXTS`).
- Thread `dropped` from `apply_analyses` into `_analysis_fp_index`.
- `tests/unit/test_issue912_analysis_fp_index_exec_skips.py` (3 cases).

## Verdict

**GO** — host-free unit tests sufficient.