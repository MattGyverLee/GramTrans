*Saved verbatim by the main session from lex-verification's returned report.*

# Cycle 20 -- lex-verification: offline verification of the floor roster

Cycle-20 offline verification of 035-engine-gap-ledger: all 8 checks PASS, MERGE-READY yes. I opened no LCM project and ran no live or integration tests.

1. PASS. The worktree is clean. HEAD and origin/035-engine-gap-ledger are both 0f31696.
2. PASS. The diff b1e6545..HEAD touches 7 files: debug/run_fullcopy_sweep.py, debug/survey_class_presence.py, class-presence-survey.md, class-presence-corpus.json, coverage-floor.json and two unit tests. There is no src/ change. `build_ws_mapping_for_mode` does not appear in the diff and census.py is untouched.
3. PASS. I re-ran the byte scan into a scratchpad file (197 projects, 137 classes). It equals the committed class-presence-corpus.json exactly once `generated_at` is ignored.
4. PASS.
   - The three floor lists hold 80, 2 and 79 classes and are pairwise disjoint.
   - No class with instances > 0 is missing from them.
   - All 3 known_absent_corpus_wide classes have 0 instances.
   - Those 3 (LexAppendix, MoStratum, PhSegmentRule) also sit in in_scope_classes. known_absent_corpus_wide is a separate annotation list, so this is not a floor-list overlap.
   - Each known_absent entry records `measured.projects_scanned: 90`, but the survey now scans 197. It is a metadata count only, not a correctness issue.
5. PASS. In a throwaway worktree at b1e6545 I copied in the new driver test and the corpus JSON. I added `raising=False` to the `scan_class_presence` monkeypatch, because the old driver has no such attribute.
   - At b1e6545 `test_mini_real_65_class_source_runs_with_every_out_class_listed` fails with the old single-class HarnessError on 'CmCell'.
   - At HEAD the same test passes.
   - I removed the throwaway worktree afterwards, and `git worktree list` is back to its original 3 entries.
6. PASS. By code reading and the new tests:
   - The check runs in `run_one_project` right after the first artifact flush and before the pinned restore, so it comes before any Target write.
   - One HarnessError names every unlisted class with its count.
   - The error is written to the artifact with status=failed, a setup-phase error entry and a reason containing every class name.
   - `test_upfront_check_names_every_unlisted_class_before_any_write` asserts the restore and transfer write list is empty and that the artifact carries the error.
   - The reconcile backstop collects all unlisted classes and then raises once.
7. PASS.
   - `tests/unit`: 6392 passed, 80 skipped, 13 xfailed, 0 failed. That is the 6386 baseline plus 6 new tests, matching the programmer report.
   - The full not-integration/not-live run: 7050 passed, 148 skipped, 340 deselected, 13 xfailed, 0 failed. That is 7044 plus 6.
   - The negative-controls freshness tests ran in those suites and passed.
8. PASS. The merge-base with origin/main is 7eff3bc. The three-way `git merge-tree` shows 0 conflicts.

MERGE-READY: yes.
