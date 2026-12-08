# Cycle 21 -- T045g merge report (programmer)

Result: gate HELD locally, merged and pushed; CI on main is RED (hermeticity defect in a new test file). #308 closed.

## Fold-in
DONE. Nothing pinned the text (no test/debug/negative-control/hash reference). Applied: D1-D4 -> #309-#312, CmMediaURI open question removed, CmRow/CmCell "ownership by CmFilter not verified live", projects_scanned 90 -> 197. Unit suite 6392 passed, 0 failed. Branch head now 46fbd05 (pushed). Live evidence remains at 0f31696 (text-only delta).

## Preconditions
- P1 branch worktree clean: PASS. P2 no FieldWorks/Flex process: PASS. P3 three-way merge-tree (merge-base 7eff3bc) 0 conflicts: PASS.

## SHAs
- BASE = 11f5e95ce24c30e486fe4c6ec8713af660694706 (unchanged at push time)
- Merged branch: 46fbd0597f770815d3fb8a5a01a3997f292ab583
- Merge SHA: 366e6b8822f96401ab67382f2e94342af00922bd
- `git diff BASE HEAD --stat -- src/`: empty.
- Install: gramtrans -> D:\Github\_Projects\_LEX\GramTrans\src (src unchanged, so fine); flexicon -> D:\Github\_Projects\_LEX\flexicon (not site-packages).

## Full suite (1 run)
3 failed, 7231 passed, 304 skipped, 13 xfailed in 130.5s. All 3 failures are exactly the #304 set (test_every_report_field_is_classified, test_us2_slots_templates_171, test_us2_171_unbound_count_matches_phase0). GATE HOLDS.

## CI proxy (offscreen)
check_suite_baseline 0; test_034_flextools_contract 0; check_shared_exceptions 0; test_034_fwglobals_only 0.

## Push / checkout
- `git push origin HEAD:main` 11f5e95c..366e6b88. User checkout ff-only: succeeded (366e6b8).

## CI
- regression run 48148379523 on main: FAILURE (gate job, "Unit suite (no new failures)"): 10 failed, 6449 passed. All 10 in tests/unit/test_035_c19_reconcile_out_of_scope.py, each `WriteSafetyError: [FR-017] projects root does not exist ... 'C:\ProgramData\SIL\FieldWorks\Projects'`. Cause: those tests drive `run_one_project` -> `resolve_projects_root`, which needs the FieldWorks projects directory; the GitHub runner has none. They pass locally only because the directory exists. This is a CI-hermeticity defect in the branch's tests (introduced at c19/c20), not a #304 failure and not waived. Fix needed: give the tests a tmp projects root (or skip when absent) and re-push. I did not fix it (outside brief).

## #308
CLOSED via the merge.

## Cleanup / deviations
Merge worktree removed, pruned; branch and its worktree untouched. Deviation: none in procedure; the CI failure is unresolved and reported.
