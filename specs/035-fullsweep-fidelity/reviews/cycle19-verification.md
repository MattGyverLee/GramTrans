*Saved verbatim by the main session from lex-verification's returned report.*

# Cycle 19 offline verification, T045g (branch 035-engine-gap-ledger)

No FLEx project was opened. No integration or live tests were run. The only worktree created was the throwaway one, and it is removed.

1. **PASS.** The worktree is clean (0 status lines). HEAD, origin/035-engine-gap-ledger and the reported head are all `b1e6545`. The commits since f1c02d6 are `d7ff5c0`, then `b1e6545`. `d7ff5c0` is the P0 fix alone (compare.py, run_fullcopy_sweep.py, negative-controls.json, new test) and carries "Fixes #308".
2. **PASS.** The `fieldplane.py` diff is a docstring change only (5 lines). `_require_in_scope` is untouched. `test_field_plane_guard_is_not_relaxed` shows `payload_equal` still raises `OutOfScopeClassError` for an OUT class, so it never returns None or True.
3. **PASS.** I copied `test_035_c19_reconcile_out_of_scope.py` into a detached worktree at f1c02d6. `test_identity_matched_out_class_object_is_listed_not_compared` fails there with `OutOfScopeClassError: [R7] class 'CmAgentEvaluation' reached the field-plane comparator`. It passes at HEAD, and the whole file passes. The throwaway worktree is removed.
4. **PASS.**
   - `test_out_bucket_detail_names_floor_list_and_presence` asserts "listed, not compared" and "excluded_present_unmeasured" in the detail.
   - The same test asserts "present in the target by identity" for the present object and "absent from the target" for the absent one.
   - It also asserts that nothing is unaccounted and calls `assert_exactly_one_bucket_each`. The driver test asserts the OUT count is 1 and the total is 2.
   - `test_unrostered_class_fails_loudly_not_out_of_scope` quotes the case of a class on no floor list: `HarnessError` "not on the coverage floor". `test_unrostered_contradiction_alone_does_not_reach_a_verdict` pins that no verdict module reads `contradictions`.
5. **PASS.** `test_consumed_ledger_entry_through_the_driver...` asserts that `lost_by_field` equals `{IN_CLASS: [Name]}` and that `lost_ledger_eligible_by_field` exists. The cycle-19 programmer fix report says the ledger test was reversed and that wrong-value and ws losses stay visible. I did not read that reversed test in `test_035_t045g_ledger.py`, so the "reversed test pins it" part rests on the report.
6. **PASS, with a caveat.**
   - All three tests (OUT class, PASS_WITH_ALLOWLIST, VACUOUS) go through the real `run_one_project`. They use the real `gather_field_plane_side` and a real `FieldPlaneComparator`, with a fake project and reader.
   - The OUT-class P0 test does not force any guards.
   - On (d): the ledger tests force every guard except TOTAL-ACCOUNTING to pass, and also COMPARISONS-PERFORMED in the VACUOUS test. `_consumed`, `finalize_verdict`, the comparator and the artifact block stay real.
   - That does not weaken check 6. What it leaves unpinned is how the ledger interacts with the other 13 guards in a full run, which only a live run covers.
7. **PASS.**
   - `tests/unit` at HEAD: 6386 passed, 0 failed, 80 skipped, 13 xfailed. The like-for-like baseline at f1c02d6 is 6371, so +15.
   - Cycle-18 selection `tests/ -m "not integration and not requires_live_project"`: 7044 passed, 148 skipped, 340 deselected, 13 xfailed, 0 failed. The cycle-18 baseline was 7029, so +15. The skip count is unchanged.
   - Negative controls are fresh: `test_035_negative_controls.py` plus `test_035_t045_coverage_and_controls.py` give 143 passed, 2 skipped. These include the staleness tests, same as cycle 18. I did not inspect the 2 skips.
8. **PASS.** `git diff origin/main...HEAD --stat -- src/` is empty. `build_ws_mapping_for_mode` has 0 occurrences in `git diff f1c02d6..HEAD`. No coverage-floor file appears in the diff.
9. **PASS.** The merge-base is 7eff3bc, and the three-way `git merge-tree` against origin/main shows 0 conflict markers. The docs commit `61a64a8` touched only `verdict-exit-model.md` and `quickstart.md`. The report `cycle19-programmer-docs.md` arrived in its own commit, `753a3a2`.

Note for cycle 20: the programmer says a cherry-pick of `d7ff5c0` onto main conflicts on `negative-controls.json`. A real merge has no conflict, because main hasn't touched the file.

**MERGE-READY: yes**
