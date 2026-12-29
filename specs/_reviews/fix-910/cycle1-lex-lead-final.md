# Issue #910 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bugs without an open PR (#319/#456 `ready-for-human`). **#892**–**#908** have open fix PRs. Filed and selected **P2** **#910**: `wordforms.plan_glosses` swallowed `WfiGlosses.GetAll` exceptions via `texts._safe`, planning empty gloss sets with no `exec_skips` sink (#138 never-silent; sibling to **#908** `plan_morph_bundles` / **#906** `plan_alignment`).

## Diagnosis

On live analyses (no offline `glosses` / `MeaningsOC` fallback), a raised `GetAll` became `[]` glosses. Preview/Move with wired `context._exec_skips` and `dropped=None` therefore omitted the read failure while `plan_analyses` still attached an empty `glosses` tuple.

## Resolution

- Replace `_safe` with explicit try/except; keep the existing attribute fallbacks when primary read fails.
- Report only when both paths yield no glosses (`_report_texts_drop`, `GrammarCategory.TEXTS`).
- `tests/unit/test_issue910_plan_glosses_exec_skips.py` (3 cases).

## Verdict

**GO** — host-free unit tests sufficient.