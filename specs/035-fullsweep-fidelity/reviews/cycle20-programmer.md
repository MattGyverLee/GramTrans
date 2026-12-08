# Cycle 20 programmer report: 45 unlisted classes, up-front check

**Branch** 035-engine-gap-ledger (pushed), based on b1e6545:
- 30d706e floor edit + survey + floor tests
- 0f31696 up-front check + collect-all backstop + driver tests

## Files changed
- `debug/survey_class_presence.py` (new): classes=None scan over the projects root, plus per-project scans for Ejagham Mini, Mbugwe LizzieHC practice, Esperanto. Deterministic JSON, one `generated_at`. Refuses `Target`. No module added under debug/fullsweep.
- `specs/035-fullsweep-fidelity/contracts/class-presence-corpus.json` (new): 197 projects scanned, Target skipped, 0 missing, 137 classes; full instances and projects_with.
- `contracts/coverage-floor.json`: +45 entries on excluded_present_unmeasured; `_source` extended.
- `class-presence-survey.md`: dated addendum (197 vs 90; LexAppendix, MoStratum, PhSegmentRule still 0; Mini byte-scan 65 = cycle-14 LCM gather 65, so the byte scan is an adequate proxy).
- `debug/run_fullcopy_sweep.py`: `out_of_scope_predicate` now collects every unlisted class (exposes `.unlisted`, `.check()`); `run_one_project` calls `.check()` after the reconcile (one HarnessError naming all). New `unlisted_classes_message`, `unlisted_source_classes`. Up-front byte scan of the source (`scan_class_presence(root, classes=None, projects=[source])`) sits after the source fingerprint and BEFORE the first restore/transfer. It raises one `[R7]` HarnessError naming every unlisted class with its count; a missing source is also refused. The error is written to the artifact (status failed, reason, errors phase `setup`) and flushed before it is re-raised. `_require_in_scope`, `payload_equal`, census.py, src/ and `build_ws_mapping_for_mode` are untouched.
- Tests: `test_035_t045h_floor_and_class_list.py` (34 becomes 79, pinned to the 45-class set; new test that every class with instances in the committed JSON is on exactly one list; candidate-wording test), `test_035_c19_reconcile_out_of_scope.py` (drive() fakes the source scan and records writes; new Mini-65 driver test, two-unlisted up-front test, backstop test, pure test).

## Final floor counts
in_scope_classes 80 (unchanged); excluded_present_unmeasured 79 (was 34); excluded_not_measurable 2; known_absent_corpus_wide 3 (unchanged). All 137 present classes sit on exactly one list.

## Tests
`python -m pytest tests/unit -q -p no:cacheprovider`: **6392 passed, 80 skipped, 13 xfailed, 0 failed** (baseline 6386 passed; +6 new). No debug/fullsweep module changed, so negative-controls.json needed no re-record; the freshness tests are in that run and passed. No integration or live tests; Target not opened.

## Deviations from the domain ruling
- By user decision: StStyle and CmBaseAnnotation use "UNMEASURED CANDIDATE" reasons (follow-ups D3 and D4), not the ruling's furniture and out-of-scope wording. Neither moved to in_scope. Discourse charts stay out of scope as ruled.
- FsOpenFeature and VirtualOrdering carry the ruling's UNMEASURED CANDIDATE reasons verbatim.
- All other reasons are the ruling's strings, parsed from its table.

## Notes
- The older driver test `test_unrostered_class_fails_loudly` now trips the up-front check; its message still contains "not on the coverage floor".
- The backstop's `.check()` raises after the reconcile walk, so the accounting is never used; the label given to an unlisted class during that walk is never a verdict.
- Main docs: troubleshooting entry "Unlisted-class HarnessError" added under section 5 of `quickstart.md`.
