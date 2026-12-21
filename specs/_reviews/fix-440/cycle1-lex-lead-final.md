# Issue #440 — PhNCFeatures guard exec_skips sink — lex-lead cycle 1 (final)

## Diagnosis

**Issue selection:** No open **P0** bugs without an open PR. Open **P1** without PR: **#22** (conflict-mode epic, not bounded), **#318** (open **#343**), **#305** (human-only). Selected newly filed **#440** (P2 **#138** never-silent slice).

`_guard_nc_features_transferred` records null-shell and partial-spec `PhNCFeatures` losses only on `context._dropped`. When Move threads `context._exec_skips` without an explicit `_dropped` list, the guard returned early and violations were invisible in `RunReport`.

## Resolution

- Add `_report_nc_features_guard_violation`: prefer `context._dropped`, else `Skip(DEPENDENCY_UNRESOLVED)` on `context._exec_skips` (`NATURAL_CLASSES`).
- Route both guard violation paths through the helper; remove the `dropped is None` early return.

## Verification

- `tests/unit/test_issue440_nc_features_guard_exec_skips.py` (2 tests, new)
- Existing `test_guard_nc_features_transferred_*` in `test_categories_phonology.py` unchanged (dropped-wired path).

**Verdict: GO** — Fixes #440; refs #138 / #132.