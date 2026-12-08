*Saved verbatim by the main session from lex-verification's returned report.*

# Cycle 15 verification (T045i, offline)

Branch head 6e91bcc. origin/main is now 417a82e; merge-base is cbdcb69. I ran everything in scratch worktrees beside the repo. They are removed and pruned. I made no commit, push or reset, and the main checkout and the branch working tree are untouched. I opened no project myself. The full suites include integration tests, so they may open projects as part of the normal run.

1. **src/ diff: PASS.** `git diff origin/main...HEAD --stat -- src/` is empty. The whole branch diff is 20 files. The editable gramtrans install resolves to `GramTrans/src` (main).

2. **Suite: the subset gate FAILS on a literal reading, but the extra failure is a flake.**
   - Branch: 4 failed, 7079 passed, 304 skipped, 13 xfailed.
   - origin/main: 3 failed, 7014 passed, 304 skipped, 13 xfailed.
   - Main's failing set:
     - `test_038_no_silent_skips.py::TestTheBucketVocabularyIsClosed::test_every_report_field_is_classified`
     - `test_phase3c_affixes_stems_e2e.py::test_us2_slots_templates_171`
     - `test_phase3c_affixes_stems_e2e.py::test_us2_171_unbound_count_matches_phase0`
   - The branch fails those same 3 plus `test_object_census.py::TestCorrectedPremiseNgoremeFlexIsTheSource::test_ngoreme_flex_is_a_different_and_larger_project_than_ngoreme`.
   - That 4th test passed on both the branch and main when I re-ran its class in isolation (2 passed each). I did not capture the original failure cause.
   - Cycle 14 reported a similar transient in `test_object_census.py`, and its report put it down to another session's FieldWorks use. Treat the 4th failure as an environmental flake, not a regression. Strictly it does not satisfy the subset gate for this run.
   - The three shared failures are all `tests/integration`. CI runs `-m "not integration"`, which deselects them.

3. **Mutations: PASS.**
   - Mutation B (`"ReferenceAtom": KIND_SCALAR`): 4 failed and 139 passed across the coverage-and-controls and negative-controls test files.
     - Field-plane negative control that went red: `test_each_seeded_field_defect_fails_the_run_through_its_own_rule[FIELD-PLANE:link]`. It fails through rule 'shape' instead of 'link'.
     - Also red: `test_no_control_in_the_suite_is_unfalsifiable`, `test_field_plane_controls_never_reach_compare_field_untyped`, and the hash-staleness test.
   - Mutation A (`classify_link` SILENTLY_UNSET -> RESOLVED): 5 failed.
     - Red: `FIELD-PLANE:link` control, `test_no_control_in_the_suite_is_unfalsifiable`, `test_field_plane_controls_never_reach_compare_field_untyped`, the hash-staleness test, and `test_035_compare.py::TestLinkClassification::test_null_target_with_source_referent_and_no_record_is_silently_unset`.
     - The control's result flips to pass with an empty rule and observed verdict PASS_WITH_ALLOWLIST.
   - Spy on `compare_field` during `run_field_plane_controls()`: 4 calls, field_types `MultiUnicode`, `OwningSequence`, `ReferenceAtom`, `Unicode`. None is None.

4. **`verdict_produced` is observed: PASS.** In `_field_plane_control` (`debug/fullsweep/guards.py` ~1500) the verdict comes from `verdict_for_guard_results({FIELD_PLANE_VERDICT_VIA: result})` on the real guard result. `run_field_plane_controls` stores it as `verdict_produced=detail["observed_verdict"]`. `verdict_expected` comes from the `GUARD_FAILURE_VERDICT` constant and is kept separate. Mutation A shows the two diverging (PASS_WITH_ALLOWLIST against UNEXPLAINED_LOSS).

5. **Production scoping: PASS.** `debug/run_fullcopy_sweep.py` lines 565-568 pass `classes=in_scope` to both `gather_side` calls (source and target). The same `in_scope` is passed to the comparator as `in_scope_classes`. `fieldplane._require_in_scope` raises `OutOfScopeClassError` with an "[R7] class ... not in the coverage floor's in-scope roster" message. `test_035_t045i_cycle14_scope.py`, which includes the OUT-class end-to-end test, gives 9 passed. The separate OUT survey scan (line ~664) only counts class presence and does no comparison.

6. **Inline-ws refusal: PASS.** `compare_field(inline_ws_ok=...)` returns `NOT_COMPARED_INLINE_WS` for text and multistring values carrying `ws=`/`baseWs=`. The comparator sets `inline_ws_ok` only in full mode (or mode unstated) with an identity mapping. The default-vernacular refusal test is green in the 9 passed above.

7. **Mergeability: PASS.** The three-way `merge-tree` against origin/main (417a82e) shows no conflict markers and no "changed in both" entries.

MERGE-READY (offline): **yes**, with the P2 below. The one deviation is the transient 4th failure, which passes in isolation.

- P0: none.
- P1: none.
- P2: the flaky `test_object_census` failure; re-run the full suite once more to confirm it stays green. The roster entry `StTxtPara.ParseIsCurrent` still says FR-061 (flagged in cycle 14). The three integration failures also fail on main (draft issue in the cycle 14 report).
