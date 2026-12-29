# Issue #908 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bugs without an open PR (#305/#22 `ready-for-human`). Labeled open bugs **#319**/**#456** are `ready-for-human`; **#892**–**#906** have open fix PRs. Filed and selected **P2** **#908**: `wordforms.plan_morph_bundles` swallowed `WfiMorphBundles.GetAll` exceptions via `texts._safe`, planning empty morph-bundle sets with no `exec_skips` sink (#138 never-silent; sibling to **#906** `plan_alignment` / `GetAnalyses`).

## Diagnosis

On live analyses (no offline `morph_bundles` / `MorphBundlesOS` fallback), a raised `GetAll` became `[]` bundles. Preview/Move with wired `context._exec_skips` and `dropped=None` therefore omitted the read failure while downstream apply treated the analysis as having no morpheme bundles.

## Resolution

- Replace `_safe` with explicit try/except; keep the existing attribute fallbacks when primary read fails.
- Report only when both paths yield no bundles (`_report_texts_drop`, `GrammarCategory.TEXTS`).
- `tests/unit/test_issue908_plan_morph_bundles_exec_skips.py` (3 cases).

## Verdict

**GO** — host-free unit tests sufficient.