# Cycle 10 -- lex-qc re-review of fix round 0c0f56c (2026-12-07)

*Saved verbatim by the main session from lex-qc's returned report (the agent cannot write files).*

QC REPORT, feature 035, cycle 10 (static review only)

Score: 91/100 (cycle 9: 79)
Recommendation: APPROVE-MERGE, conditional on the 034 exception row below. That row is a process gate, not a code defect.

(a) P1.1 is closed.
- `survey_for_coverage` (debug/run_fullcopy_sweep.py:620-674) runs a separate `scan_class_presence` over `floor.excluded_present_unmeasured` for the source project only. It merges the counts into the survey `classify_coverage` reads, with 0 when a class was scanned and is absent.
- `record_plane_2_measurements` calls it at :734. `run_one_project` passes `projects_root` and `source_name` at :1194-1195.
- A failed scan is visible, not zeroed. Raised exceptions and a missing source project both append an `artifact.errors` entry. The OUT keys stay absent and `excluded_survey_measured=False` is passed on. `reports_clean` goes False and `as_dict` carries the flag (coverage.py:547, :603).
- The FR-098 scan (:810) is untouched, so no corroboration is emitted for OUT classes.
- The new tests use a real tmp `.fwdata` and the real scan, and the failure paths are covered.

(b) P1.2 is closed.
- `test_r7_specific_no_reader_classes_are_unreachable_and_unmeasured` (floor_and_class_list.py:194-218) asserts that PhCode and CmTranslation are in `unreachable`, and that `status_for` returns NOT_EVALUATED for both.
- It does not force comparisons to 0.
- The programmer's report says COVERAGE_CLAIM and FIELD_LOSS_CLAIM now have a TEMPORARY comment naming T045i. I did not open that comment in coverage.py:128-129. The test docstring does say the claims are temporary.

(c) P2s are closed.
- `status_for` (coverage.py:549-564) never raises for an OUT class and never returns clean. It returns PRESENT_UNMEASURED when instances > 0, otherwise NOT_EVALUATED. An unknown class still raises.
- A test asserts the MoInsertNC and MoModifyFromInput reasons cite `_PROCESS_UNEXERCISED_CLASSES` and no longer say "rarely used".
- The programmer's report says the abstract flags were checked against MasterLCModel.xml (FsAbstractStructure, MoRuleMapping and PhContextOrVar are abstract; MoInsertNC and MoModifyFromInput are not). I did not re-verify them, since the task was static.
- I did not read the census.py rewrap. The programmer says it is comment-only.

(d) Regressions and new silent-zero paths: none found.

P0: none.
P1: none in code.

P2
1. floor_and_class_list.py:209-212. The R7 test passes `comparisons={}` and mixes PhCode and CmTranslation in with other classes. Every class lands in NOT_EVALUATED under `PRESENT_BUT_NEVER_COMPARED`, so the status assertions cannot tell "no reader" from "never compared". The `unreachable` assertion is the only discriminating one. This is acceptable, but add a comment saying so.
2. out_survey.py tests. They call `survey_for_coverage` directly, not `record_plane_2_measurements`, so the wiring at :734 and :1194 is verified by reading the code, not by a test. This is a low risk, and one thin integration test with a stub comparator would close it.
3. run_fullcopy_sweep.py:661-668 versus :669-673. The exception path and the not-found path write errors with different shapes (the second has an empty traceback). This is cosmetic.

Shared-file note: census.py is shared with feature 034's exception list, and `check_shared_exceptions.py` flags it as SC-014. The programmer says the file already differed from main before this round, from T045h commit 83a030f. The cycle-10 edit is comment-only, but the file is still a shared one. A 035 branch editing it needs a row in 034's plan.md exception table before merge, whether or not CI runs the script. Add that row, then merge.

Files reviewed under D:/Github/_Projects/_LEX/GramTrans-035-engine-gap-ledger/:
- debug/run_fullcopy_sweep.py
- debug/fullsweep/coverage.py
- tests/unit/test_035_t045h_out_survey.py
- tests/unit/test_035_t045h_floor_and_class_list.py
