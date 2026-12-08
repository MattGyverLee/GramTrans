# Cycle 16 -- T045i merge report (programmer)

Result: gate HELD, merged and pushed, CI green.

## Preconditions
- P1: tasks.md status empty (clean). PASS.
- P2: no FieldWorks/Flex process in tasklist (grep rc=1). PASS.
- P3: fetch done; three-way `git merge-tree` (merge-base cbdcb69) vs origin/main: 0 conflict markers / "changed in both". PASS.

## SHAs
- BASE = b08c201d8fc247ca848251617a889d153b93c432 (origin/main; unchanged at push time)
- Branch merged: 6f11f93 (origin/035-engine-gap-ledger)
- Merge SHA = bea4c259f50423fb0e9a38932a8bcdca74103c44
- `git diff BASE HEAD --stat -- src/` empty.
- Install: gramtrans -> D:\Github\_Projects\_LEX\GramTrans\src\gramtrans (main checkout); flexicon -> D:\Github\_Projects\_LEX\flexicon\flexicon (not site-packages).

## Full suite (1 run of max 2)
`python -m pytest tests/ -q -p no:cacheprovider` (merge worktree GramTrans-merge-035-t045i)
Result: 3 failed, 7082 passed, 304 skipped, 13 xfailed in 160.74s.
Failures (all in the known main set; rule a, GATE HOLDS):
- tests/integration/test_038_no_silent_skips.py::TestTheBucketVocabularyIsClosed::test_every_report_field_is_classified
- tests/integration/test_phase3c_affixes_stems_e2e.py::test_us2_slots_templates_171
- tests/integration/test_phase3c_affixes_stems_e2e.py::test_us2_171_unbound_count_matches_phase0
No other failures; no census flake; no BASE comparison worktree needed.

## Local CI proxy (QT_QPA_PLATFORM=offscreen)
- check_suite_baseline.py: exit 0 (0 failing, 0 baseline entries)
- test_034_flextools_contract.py: exit 0 (72 passed)
- check_shared_exceptions.py: exit 0 (0 shared-code changes). Note the workflow step is skipped on main anyway (034-/039- refs only).
- test_034_fwglobals_only.py: exit 0 (84 passed)

## Push / checkout
- Push: `git push origin HEAD:main` b08c201d..bea4c259 (origin/main was still BASE).
- User checkout ff-only: succeeded (fast-forward to bea4c25).

## CI
- regression run 48101638591 on main: success.
- check_shared_exceptions post-push: step skipped by workflow condition (main ref); local result above is exit 0.

## Cleanup
- Merge worktree removed and pruned. 035-engine-gap-ledger branch and worktree untouched.

## Deviations
- None. P2 first findstr attempt mis-parsed args; re-checked with grep.
