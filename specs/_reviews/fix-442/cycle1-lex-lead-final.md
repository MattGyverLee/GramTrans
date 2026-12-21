# Issue #442 — PhNCFeatures partial spec exec_skips sink — lex-lead cycle 1 (final)

## Diagnosis

**Issue selection:** No open **P0** bugs without an open PR. Open **P1** without PR: **#22** (conflict-mode epic — not bounded), **#318** (open **#343**), **#305** (human-only). Selected newly filed **#442** (P2 **#138** / **#132** never-silent slice).

In `natural_classes_execute_action`, when source and target `FeaturesOA` are both non-null but the target holds fewer `FeatureSpecsOC` than source, the partial-loss branch appended a `DroppedItemRecord` only when `context._dropped` was wired. Move always threads `context._exec_skips`; when `_dropped` is absent the loss was invisible in `RunReport` — same visibility contract closed for the tail guard in **#440** (open **#441**).

## Resolution

- Add `_report_phncfeatures_fidelity_loss`: prefer `context._dropped`, else `Skip(DEPENDENCY_UNRESOLVED)` on `context._exec_skips` (`NATURAL_CLASSES`).
- Route the create-time partial spec-count branch through the helper.

## Verification

- `tests/unit/test_issue442_nc_partial_exec_skips.py` (2 tests, new)
- Existing PhNCFeatures execute/guard tests in `test_categories_phonology.py` unchanged

**Verdict: GO** — Fixes #442; refs #138 / #132.