# Cycle 11 -- programmer merge report

- Merge commit: 3f16525 (--no-ff of origin/035-engine-gap-ledger 0c0f56c onto a336a74). Clean, no conflicts.
- Suite (check_suite_baseline.py): 6833 passed, 0 failed, 148 skipped, 13 xfailed; baseline empty.
- test_034_flextools_contract + test_034_fwglobals_only: 156 passed.
- Import path: gramtrans is editable-installed from the main checkout, so PYTHONPATH=<temp worktree>/src was set; confirmed gramtrans.__file__ resolved to the temp worktree.
- check_shared_exceptions.py: EXIT 1 (expected 0). "[FAIL] Unlisted shared-code change (SC-014, FR-020): src/gramtrans/Lib/census.py". Informational only (CI does not run it); consistent with lead's no-exception-row ruling for 034.
- Push: origin HEAD:main a336a74..3f16525, accepted (no force).
- Local main: git merge --ff-only origin/main succeeded to 3f16525; dirty files untouched.
- CI: regression run 47919095134, conclusion success, no failing jobs.
- Cleanup: temp worktree removed, branch 035-merge-tmp deleted. stash@{0} and 035 branch/worktree untouched.

## Anomalies
1. First temp worktree was under %TEMP%; test_object_census snapshot tests assert no "temp"/"tmp" in the path and failed (2 tests, path artifact). I discarded that unpushed worktree/branch and redid the merge in D:/Github/_Projects/_LEX/GramTrans-merge-035-tmp (same message; merge sha differs from the discarded aa86f4c).
2. A failed `git worktree move` made one suite run execute in the main checkout (pre-merge a336a74); it gave 1 unrelated failure and was disregarded. That run only executed tests; no git state was changed there.
3. check_shared_exceptions exit 1 as noted above.
