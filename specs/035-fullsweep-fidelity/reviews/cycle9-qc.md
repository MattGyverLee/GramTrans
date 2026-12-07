# Cycle 9 -- lex-qc review of T045h(+T069) landing 83a030f (2026-12-07)

*Saved verbatim by the main session from lex-qc's returned report (the agent cannot write files).*

Score 79/100, P0 count 0. Recommendation: FIX-ISSUES (two P1s, then approve). Review was static (Read/Grep/Glob only, no git, no test run).

**Gates**
- Pattern audit: N/A, this is a feature landing, not a bugfix.
- Live-LCM evidence: N/A. It touches no Operations class, factory call, setter or write path; the contract files, census constants and harness code are not an LCM call.

**P1**
1. `present_unmeasured` is dead in the real sweep.
   - `D:/Github/_Projects/_LEX/GramTrans-035-engine-gap-ledger/debug/run_fullcopy_sweep.py:747-749` calls `scan_class_presence(classes=in_scope, ...)`. `classify_coverage` is fed `source_objects` at :677.
   - Neither contains the 34 OUT classes, so `instances.get(cls, 0)` is always 0 for them (`coverage.py:701-709`). A source holding `Note` or `MoDeriv` instances reports `reports_clean` True on this path.
   - The unit test (`test_035_t045h_floor_and_class_list.py:152-162`) passes only because it hand-injects `survey["Note"]=5`.
   - Fix: scan `in_scope + excluded_present_unmeasured`, and add a test that goes through `scan_class_presence`. The programmer's "never clean" claim holds only for the unit path.
2. The R7 test is weak, so (d) is only partly enforced.
   - `test_r7_claim_wording_...` (:177-191) asserts `dispatchable | unreachable == IN_SET`, which is a tautology.
   - Its last loop gets NOT_EVALUATED by forcing `comparisons=0`, so it never checks that a reader-less class reads "unmeasured".
   - Fix: assert the specific no-reader classes (e.g. PhCode, CmTranslation) land in `unreachable`.
   - Also, `COVERAGE_CLAIM` and `FIELD_LOSS_CLAIM` (`coverage.py:122-123`) are unconditional constants. They stay "listed, not compared" and "not measured" even after a reader lands, which makes them stale and misleading. This is acceptable for now but should be documented as temporary.

**P2**
- `census.py:325` has a single very long comment line that breaks the file's wrapping. Same-line prose is also mixed into a NOTE block.
- The fields are uneven. A class with the `excluded_present_unmeasured` flag has no `status_for` path, so `CoverageReport.status_for("Note")` raises "not on the floor". That contradicts the docstring at `coverage.py:125-127` ("never 'not on the floor'").
- `CmDomainQ` (7938) and `CmPerson` are `required` with `engine_can_create` True, but they have no create site. Every live census will fail the gate on the 7938 -> 0 shortfall unless the stock questions are present on the target. The programmer flagged this. Confirm it is intended and record it in the T045g ledger plan.
- OUT reasons for the 5 added classes are not in R1, so they cannot be "verbatim":
  - `FsAbstractStructure`, `MoRuleMapping` and `PhContextOrVar` reuse the abstract wording. This is plausible, but unverified against LCM.
  - `MoInsertNC` and `MoModifyFromInput` reuse the "rarely used FLEx features" wording. They are concrete. The closure report shows 0/0 instances and "held in `_PROCESS_UNEXERCISED_CLASSES`", so "absent from corpus" is true but "rarely used" is a guess.
- `coverage.py:710-721`: a class in `excluded_not_measurable` that has instances is still silently skipped (pre-existing). Low risk because they are abstract.

**Checks**
- (a) IN set is exactly the 11 classes. `in_scope_classes` has 80, including `CmDomainQ`. OUT has 34. Recount: R1 minus `CmDomainQ` gives 29 (the 8 abstract classes minus `MoForm` and `MoMorphSynAnalysis` leaves 6), plus 5 added. R1 reasons are verbatim for the R1 classes. OK.
- (b) The new field is justified. `census.py` treats every `excluded_not_measurable` row as a class the inventory must list (CP-1). The load-time checks are: non-empty reason, duplicate, and pairwise overlap of in-scope, not-measurable and present-unmeasured. `known_absent` is covered by the existing stray check. `as_dict` round-trips. Design OK, but see P1.1 for enforcement.
- (c) The `categories.py` citations I checked all match: :10517, :10526, :10527, :11527, :11723, :13345, :13476/:13483, :16387, :16427, :17835-17837, :19399, :19485, :4983, :12900, :13009. `CmPerson` and `CmDomainQ` are `[]` plus `owned-only-never-created`, which is defined in the map. OK.
- (e) Pins moved to exact values: 80, twelve unmapped, and the phonemes two-carrier test. No loosened bounds, no skips, and no deletions in the files I read. The `>=69` floor test was left alone and is still a valid lower bound. Partial: I read only `test_035_class_category_map.py` and the new test file.
- (f) and (g): The changed-file list excludes `tests/integration/_snapshots/`, `specs/038-*`, `CLAUDE.md`, `STATUS.md`, `.crew-handoff.json` and `known-failures.txt`. I cannot verify this independently without git. Please confirm with `git diff --stat` against the merge base.
- (h) Error handling in `coverage.py` is consistent and fail-loud. The weak point is P1.1.

Files: `D:/Github/_Projects/_LEX/GramTrans-035-engine-gap-ledger/debug/fullsweep/coverage.py`, `.../debug/run_fullcopy_sweep.py`, `.../tests/unit/test_035_t045h_floor_and_class_list.py`, `.../src/gramtrans/Lib/census.py`.
