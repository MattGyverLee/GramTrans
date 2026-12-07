# Cycle 10 -- programmer fix round (2026-12-07)

Commit 0c0f56c on 035-engine-gap-ledger, pushed. Nothing merged to main.

## Suite counts
- Before: not re-run at STEP 0 (HEAD content unchanged since cycle 9); cycle-9 figure used: 6827 passed / 0 failed.
- After: 6833 passed, 148 skipped, 13 xfailed, 340 deselected, 0 failed (+6 = my new tests). known-failures.txt empty, untouched.
- test_034_flextools_contract + test_034_fwglobals_only: 156 passed.
- check_shared_exceptions.py: FAILS on src/gramtrans/Lib/census.py (SC-014 unlisted shared change). PRE-EXISTING: census.py already differed from origin/main from T045h (83a030f). My edit there is comment-only (rewrap). It needs a plan.md exception row (034) or the merge to main will trip it. Flag for lead.

## FIX 1 (P1.1)
New helper `survey_for_coverage` in debug/run_fullcopy_sweep.py, called by `record_plane_2_measurements` (new kwargs projects_root, source_name, passed from run_one_project). Call order confirmed: plane 2 runs at ~:1125, the FR-098 scan later at ~:1138 over in_scope only. The helper runs a SEPARATE scan_class_presence (classes = floor.excluded_present_unmeasured, source project only) and merges counts (0 when scanned-and-absent) into the survey classify_coverage reads. FR-098 scan untouched.
Failure visibility: a failed or impossible scan appends an artifact.errors entry ("OUT-class survey not measured" / "scan failed"), leaves the OUT keys ABSENT (never 0), and passes `excluded_survey_measured=False` to classify_coverage (new kwarg). CoverageReport gains `excluded_survey_measured` (in as_dict) and reports_clean is False when it is False.
Tests (tests/unit/test_035_t045h_out_survey.py, real tmp .fwdata + real scan): test_real_path_surfaces_present_unmeasured_note (Note=3, not clean), test_failing_out_scan_is_visible_not_an_empty_present_unmeasured, test_missing_source_project_is_visible.

## FIX 2 (P1.2)
Added test_r7_specific_no_reader_classes_are_unreachable_and_unmeasured (PhCode, CmTranslation in `unreachable`; NOT_EVALUATED with comparisons={} not forced to 0; claim constants asserted). All 11 IN classes currently have no reader. TEMPORARY comment block added above COVERAGE_CLAIM/FIELD_LOSS_CLAIM in coverage.py naming T045i.

## FIX 3
- a. `status_for` returns STATUS_PRESENT_UNMEASURED (instances>0) or STATUS_NOT_EVALUATED for OUT classes; unknown class still raises. Test: test_status_for_excluded_present_unmeasured_class_never_raises.
- b. census.py comment rewrapped; verified present in 0c0f56c.
- c. coverage-floor.json: MoInsertNC and MoModifyFromInput reasons now state 0 instances in corpus prescan, held in categories.py _PROCESS_UNEXERCISED_CLASSES, no field reader. Test: test_out_reasons_for_moinsertnc_and_momodifyfrominput_state_the_measurement. No other mirror of the reason text found.
- d. Abstract check, liblcm/src/SIL.LCModel/MasterLCModel.xml (liblcm c4d88bb6): FsAbstractStructure line 1428 abstract="true"; MoRuleMapping line 3995 abstract="true"; PhContextOrVar line 4205 abstract="true". Confirmed; reasons unchanged. (MoInsertNC/MoModifyFromInput are abstract="false", consistent with fix c.)

## Files changed
debug/fullsweep/coverage.py, debug/run_fullcopy_sweep.py, src/gramtrans/Lib/census.py, specs/035-fullsweep-fidelity/contracts/coverage-floor.json (worktree), tests/unit/test_035_t045h_floor_and_class_list.py, tests/unit/test_035_t045h_out_survey.py (new).
Note: worktree has `stash@{0}: autostash` (from the earlier merge, not mine).
