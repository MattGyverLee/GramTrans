*Saved verbatim by the main session from lex-verification's returned report.*

# Cycle 13 -- lex-verification: T045i offline evidence

Offline only. No FieldWorks project was opened. I made no commit, push or reset, and I did not touch the main checkout or the branch worktree. The two scratch worktrees are removed and pruned (verified with `git worktree list`).

## 1. SUITE -- FINDING (claim does not reproduce)
- Command: `python -m pytest tests/ -q -p no:cacheprovider` in the branch worktree (config: `pyproject.toml` `testpaths=["tests"]`).
- Result: **3 failed, 7063 passed, 304 skipped, 13 xfailed** in 110 s. The claim was 6882 passed / 0 failed.
- The 3 failures:
  - `tests/integration/test_038_no_silent_skips.py::TestTheBucketVocabularyIsClosed::test_every_report_field_is_classified`. RunReport fields `deferred_links`, `deferred_link_results` and `deferred_link_failures` are unclassified.
  - `test_phase3c_affixes_stems_e2e.py::test_us2_slots_templates_171` ("expected 12 MSA-slot wires, got 0").
  - `test_phase3c_affixes_stems_e2e.py::test_us2_171_unbound_count_matches_phase0`.
- They are pre-existing and not caused by the branch. I reran the same two files in a detached worktree at the merge-base `cbdcb69` and got the same 3 failures. The branch diff `cbdcb69..361b8bb` touches no `src/` file.
- The count differs from the claim, and `.github/known-failures.txt` has 0 entries, yet 3 tests fail. Either the programmer ran a narrower selection or the environment differs.
- `gramtrans` resolves to `D:\Github\_Projects\_LEX\GramTrans\src` (the main checkout's editable install), not the branch worktree. That is harmless here because the branch changes no `src/`.
- `flexicon.__file__` = `D:\Github\_Projects\_LEX\flexicon\flexicon\__init__.py`. PASS.

## 2. NEGATIVE CONTROLS -- FINDING (P1: field-plane controls guard the legacy fallback)
**(i) PASS.** The controls execute the defects rather than re-stamping hashes.
- `_cmd_negative_controls` (`debug/run_fullcopy_sweep.py:1716`) calls `outcomes = run_negative_controls()`, then `write_negative_controls(...)`.
- `run_negative_controls` (`debug/fullsweep/guards.py:1545`) runs `res = fn(ctx)` on a seeded context for each guard. It then calls `run_field_plane_controls()`.
- `_field_plane_control` builds a real `FieldPlaneComparator`, runs `reconcile_objects(..., payload_equal=comparator.payload_equal)` and then `guard_total_accounting`.
- A control that does not fail is flagged `unfalsifiable`.
- Caveat: `write_negative_controls` records `verdict_produced` from a static table (`GUARD_FAILURE_VERDICT[...]`) and only flags `unfalsifiable` when a defect does not fail. The recorded verdict token is therefore not an observed value.

**(ii) FINDING (P1).** None of the 4 FIELD-PLANE controls supplies a field type, so all four reach the legacy shape-inference fallback.
- `_ControlCensus` (`guards.py` ~1386) exposes only `.values`, with no `.coverage`.
- `FieldPlaneComparator._field_type` (`fieldplane.py:869-880`) reads `cov.field_types` from `.coverage`, so it returns `None`.
- `compare_field` (`fieldplane.py:536`) then takes the `else` branch (`classify_value_kind(...)`, `order_name = field_name`) instead of `kind_for_cellar_type`.
- I spied on `compare_field`. The `field_type` values passed across the 4 controls were `[None, None, None, None]`.
- Mutation B (below) confirms the consequence.

**(iii) Mutation probe.** The scratch worktree was at 361b8bb. The same two test files were used each time: `test_035_negative_controls.py` and `test_035_t045_coverage_and_controls.py`.
- Baseline: 141 passed, 2 skipped.
- **Mutation A**, shared link rule. In `compare.py` `classify_link`, `return LinkResult(LINK_SILENTLY_UNSET,` became `return LinkResult(LINK_RESOLVED,`.
  - Controls: `FIELD-PLANE:link verdict=None findings=0 guard_result=pass`, so it is unfalsifiable.
  - Tests: 3 failed (`test_each_seeded_field_defect_fails_the_run_through_its_own_rule[FIELD-PLANE:link]`, `test_every_recorded_control_is_current_against_its_own_modules`, `test_no_control_in_the_suite_is_unfalsifiable`).
  - Result: the controls catch this mutation.
- **Mutation B**, typed path only. In `fieldplane.py` `KIND_BY_CELLAR_TYPE`, `"ReferenceAtom": KIND_REFERENCE` became `KIND_SCALAR`.
  - All 4 controls still gave `UNEXPLAINED_LOSS` with the right rule.
  - Only the hash-staleness test failed (1 failed, 140 passed).
  - Result: the production typed dispatch has no behavioural negative control.
- Restored with `git checkout`: 141 passed again.
- Recommendation: give `_ControlCensus` a `coverage` with `field_types` (the real `FieldCensus` shape, or a stub with `field_types`) so the controls exercise the typed path. Re-record afterwards.

## 3. expected-divergent.json -- PASS
- Key used: (class, field). Old 175 entries, new 402, no duplicate keys.
- (i) Removed: none. Changed: none. After dropping the added entries, the canonical sorted dumps of the entries are equal.
- Top-level keys are identical. `populated_by`, `governs`, `derivation` and `compared_not_excluded` differ in text only. I did not itemise those text changes.
- (ii) The 227 new entries break down as:

| Category | Count |
|---|---|
| Guid (FR-058) | 80 |
| ClassID (FR-060) | 80 |
| OwnOrd (FR-059) | 31 |
| OwningFlid (FR-060) | 31 |
| Time (FR-055/056) | 4 |
| ParseIsCurrent (FR-061) | 1 |
| Other | 0 |

  - The total is 227.
  - There are no `OwnerPlacement` entries, which is correct because it is compared.
  - Each of the 80 in-scope classes has both a Guid and a ClassID entry.
- (iii) Present: CmAnthroItem.DateCreated and .DateModified, PhPhonRuleFeat.DateCreated and .DateModified, StTxtPara.ParseIsCurrent. All 27 Time fields (13 classes x 2, plus StText.DateModified) are in the roster, and all of them are in the 80.
- (iv) `WfiWordform.SpellingStatus` has no entry, so it stays compared.
- (v) The canonical re-dump is 1324 lines old and 2920 lines new. The added entries alone are 1591 canonical lines. The old entries are unchanged, so growth is entries plus re-serialisation.

## 4. CONTRACT_CLASS_COUNT -- PASS
- 97 counts the distinct classes carrying roster entries, not the in-scope roster.
- It is the union of the original 66 measured classes and the 80 in-scope classes: 49 are in both, 17 are old-only, and 31 are in the 80 but not in the old 66.
- 80 in-scope classes + 17 legacy out-of-scope classes = 97.
- The 31 matches the 31 new OwnOrd/OwningFlid entries.
- The 17 legacy classes are CmAgentEvaluation, CmAnnotationDefn, CmCell, CmFilter, CmOverlay, CmPossibilityList, CmResource, CmRow, DsDiscourseData, FsFeatureSystem, LangProject, LexDb, MoMorphData, PhPhonData, PhPhonemeSet, RnResearchNbk and StStyle.
- This is a legitimate different quantity, consistent with the programmer's own comment at `test_035_compare.py:99-102`. It is not a symptom of anything wrong.

## 5. MERGEABILITY -- PASS
- The merge-base is `cbdcb69`. `origin/main` is 1 commit ahead (`8cb22c2`, the cycle-12 programmer report only).
- `git merge-tree $MB origin/main 361b8bb` gave 0 "changed in both" and 0 conflict markers.
- `origin/035-engine-gap-ledger` = 361b8bb.
- `gh run list --branch 035-engine-gap-ledger --limit 3` returned no runs, so there is no CI signal.

## Overall: NOT MERGE-READY
- P1: the 4 FIELD-PLANE negative controls only exercise the legacy shape-inference fallback, because `field_type` is `None`. Mutation B proves the production typed rule selection has no behavioural control.
- The "6882 passed / 0 failed" claim did not reproduce: I got 3 failed, 7063 passed. The failures are pre-existing at the merge-base. Reconcile the count and the failures, or add them to known-failures, before merging.
- Items 3, 4 and 5 are clean.
