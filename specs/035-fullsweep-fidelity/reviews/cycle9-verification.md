# Cycle 9 -- lex-verification of T045h(+T069) landing 83a030f (2026-12-07)

*Saved verbatim by the main session from lex-verification's returned report (the agent cannot write files).*

PASS
T045h(+T069) landing at 83a030f verified; all 11 classes in scope, suite 6827 passed / 0 failed, branch fast-forwards onto main.

1. [PASS] Git state.
   - `git status -sb` printed `## 035-engine-gap-ledger...origin/035-engine-gap-ledger` with no ahead/behind.
   - HEAD is `83a030f98f161d087cc73bace997b404fb404afe`, which matches the report.
   - `git merge-base --is-ancestor origin/main HEAD` returned ANC_OK. `--is-ancestor e0f427a HEAD` returned E0F_OK.

2. [PASS] `derive_class_list()` called directly from `census.py`.
   - It returned 82 entries and `required_classes` has 80.
   - All 11 named classes are in `required_classes` (missing list is `[]`). They are PhCode, CmTranslation, MoAffixProcess, FsComplexValue, PhIterationContext, PhPhonRuleFeat, CmPerson, CmDomainQ, MoCopyFromInput, MoInsertPhones and PhVariable.
   - `CENSUS_ADDITIONS == ()`.
   - `census.REQUIRED_CLASS_COUNT == 80`, equal to the measured 80.
   - No CP-1, CP-2 or CP-4 error was raised.

3. [PASS] Coverage floor, loaded with `load_coverage_floor()` and checked against the raw JSON.
   - `as_dict()` contains `excluded_present_unmeasured` with 34 rows. It matches the raw JSON exactly, so the key is not dropped.
   - Empty reasons: none.
   - Duplicates: 0.
   - The three lists (80 in-scope, `excluded_not_measurable`, the new 34) overlap pairwise in nothing.

4. [PASS] `python .github/scripts/check_suite_baseline.py`.
   - Result line: `== 6827 passed, 148 skipped, 340 deselected, 13 xfailed in 285.91s ==`.
   - `failing now: 0`, `baseline entries: 0`, then `[PASS] No new failures`.
   - Failing ids: none. This matches the programmer's post-change figures. The pre-change baseline was 6811 passed with 0 failed, so the gain is +16, which the report attributes to the new test file.
   - `.github/known-failures.txt` has zero non-comment lines. `git diff origin/main HEAD` on it is empty, so it is unchanged.

5. [PASS] `pytest tests/unit/test_034_flextools_contract.py tests/unit/test_034_fwglobals_only.py -q` gave `156 passed in 15.32s`.

6. [PASS] Merge simulation.
   - This git has no `merge-tree --write-tree`, so I used the three-way form `git merge-tree <base> origin/main HEAD`. It found 0 conflict markers.
   - `merge-base origin/main HEAD` is `e0f427a0d24b...`, the same as `origin/main`. The merge to main is therefore a pure fast-forward and cannot conflict.
   - I did not touch main or create a worktree.

7. Skipped. FLExToolsMCP was unavailable, and the changes are not an LCM write path. No project was opened, and nothing was written.

Notes:
- The programmer's claims all held, so there are no discrepancies.
- The report flags that CmDomainQ and CmPerson will show a live-census shortfall when the target lacks stock entries. That is intended per the report, but the reviewer should confirm it. I did not test it live.
- Verdict covers unit and static checks only (no live LCM was used).

*Main-session addendum (2026-12-07): QC items (f)/(g) confirmed by `git diff --name-only 3fa6299 83a030f` -- 9 files changed; none under tests/integration/_snapshots/, specs/038-*, CLAUDE.md, STATUS.md, .crew-handoff.json or .github/known-failures.txt.*
