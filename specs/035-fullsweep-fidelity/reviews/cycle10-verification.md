# Cycle 10 -- lex-verification of fix round 0c0f56c (2026-12-07)

*Saved verbatim by the main session from lex-verification's returned report (the agent cannot write files).*

VERIFICATION, cycle 10, fix commit 0c0f56c (on 83a030f). All live data read-only. Nothing written.

1. PASS. Changed files: debug/fullsweep/coverage.py, debug/run_fullcopy_sweep.py, specs/035-fullsweep-fidelity/contracts/coverage-floor.json, src/gramtrans/Lib/census.py, tests/unit/test_035_t045h_floor_and_class_list.py (+48, no removed lines), tests/unit/test_035_t045h_out_survey.py (new). None are under _snapshots, specs/038-*, CLAUDE.md, STATUS.md, .crew-handoff.json or known-failures.txt. No test was deleted, skipped or loosened.

2. PASS. check_suite_baseline: 6833 passed, 148 skipped, 13 xfailed, 340 deselected, 0 failed. That meets the expected 6827/0. known-failures.txt has 0 non-comment entries and is unchanged. test_034_flextools_contract plus test_034_fwglobals_only: 156 passed.

3. PASS. The scan_class_presence byte scan of Ejagham Mini found 3 of the excluded_present_unmeasured classes present:
   - CmAnnotationDefn 15
   - CmPossibilityList 35
   - CmAgentEvaluation 8
   - The other OUT classes are 0.
   - Mbugwe LizzieHC practice has the same 3 classes (15 / 36 / 8).
   - Esperanto holds the most:
     - ChkTerm 6428
     - ScrTxtPara 1321
     - Publication 5
     - PubHFSet 8
     - plus the same 3 classes as above (15 / 37 / 8)
   Real wiring: I ran survey_for_coverage (debug/run_fullcopy_sweep.py:620) with source_name='Ejagham Mini' on the real projects root, then classify_coverage.
   - measured=True, errors=[].
   - present_unmeasured = [CmAgentEvaluation 8, CmAnnotationDefn 15, CmPossibilityList 35].
   - reports_clean=False.
   The wiring is reached from record_plane_2_measurements (line 734), and run_one_project passes projects_root and source_name (lines 1194-1195, 1210-1211).

4. PASS. test_failing_out_scan_is_visible_not_an_empty_present_unmeasured monkeypatches scan_class_presence to raise.
   - It asserts measured=False and an artifact.errors entry "OUT-class survey ...".
   - It asserts the OUT keys are absent from the survey (not 0).
   - It asserts reports_clean=False and as_dict()["excluded_survey_measured"] is False.
   test_missing_source_project_is_visible covers the missing-project case. Both are in the passing suite.

5. Measurement only.
   - CmDomainQ: Ejagham Mini 7938, Target 7938.
   - CmPerson: 1 in each, and the guid lists are identical.
   - GUID overlap for CmDomainQ: 0 of a 50-guid random sample (seed 1) appear in Target. Full-set overlap is also 0 of 7938.
   - The counts match but the identities are fully disjoint, so Target's copy was not derived from Ejagham Mini's GUIDs.
   - The scan reports "skipped: ['Target']" because that project is not a scannable source in that root. I read its .fwdata directly instead.

6. check_shared_exceptions.py is at .github/scripts/. CI would not go red on main.
   - regression.yml line 83 runs it only when the head_ref or ref_name starts with '034-' or '039-'. The comment there says features 035-038 and later fixes are deliberately not governed.
   - On branch 035-engine-gap-ledger it is skipped in CI, and on main (ref_name 'main') it is skipped too.
   Run on the branch (base origin/main) it exits 1. Exact output:
   - "[INFO] shared files changed: 1 / changed: src/gramtrans/Lib/census.py"
   - "[FAIL] Unlisted shared-code change (SC-014, FR-020): src/gramtrans/Lib/census.py"
   - "Either revert the change, or add a row to the exception table in specs/034-standalone-windows-app/plan.md justifying it..."
   Run in the main checkout it exits 0: "0 shared-code change(s), all enumerated in the plan."
   The expected row is in specs/034-standalone-windows-app/plan.md, in the exception table. It must match the regex ^\|\s*(\d+)\s*\|\s*`([^`]+)`\s*\| (number, then a backticked path) and would be "| 22 | `src/gramtrans/Lib/census.py` | justification |". The table has 18 rows now. A row is not needed for CI, only if a 034- or 039- branch ever carries this diff.
   census.py differs from origin/main by 12 insertions and 37 deletions (since T045h). That is more than the comment-only rewrap the programmer's report describes. The lead may want to confirm the other changes are intended.
