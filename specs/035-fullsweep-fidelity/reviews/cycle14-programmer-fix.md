# Cycle 14 -- programmer fix round (T045i)

Branch `035-engine-gap-ledger`, head **6e91bcc** (pushed; not merged; no `src/` touched). Main: tasks.md edit `60bb7ba`. Target was left in its post-transfer state by cycle 13 and was NOT touched. Only `Ejagham Mini` was opened (read-only, child processes).

## Per item
1. **OUT classes (7eaa995).** `run_fullcopy_sweep.py` `build_field_plane` loads the floor and passes `classes=in_scope` to both gathers; passes `in_scope_classes` to the comparator. `fieldplane.py` new `OutOfScopeClassError` (names class + R7), raised in `payload_equal` and at construction if a census holds an OUT class. Tests `tests/unit/test_035_t045i_cycle14_scope.py`: spy pins `classes=` (equals floor in-scope, disjoint from OUT); end-to-end fake with `Note` present on both sides: run completes, `Note` never read, no comparisons, coverage claim "listed, not compared"; guard fires before `category_for`.
2. **Controls (7eaa995, 4914b29).** `guards.py` `_ControlCensus` now has `.coverage` with `field_types` (`_FIELD_PLANE_TYPES`), so controls go through `kind_for_cellar_type`. Spy test asserts no `compare_field` call has `field_type=None`. `verdict_produced` is now observed (`verdict_for_guard_results({guard: result})`), `verdict_expected` kept alongside. `negative-controls.json` re-recorded (twice, last after the item-5 fieldplane edit).
   **Mutation B proof** (scratch copy in the session scratchpad, `"ReferenceAtom": KIND_REFERENCE -> KIND_SCALAR`):
   `pytest test_035_t045_coverage_and_controls.py test_035_negative_controls.py` -> `4 failed, 139 passed`: `test_each_seeded_field_defect_fails_the_run_through_its_own_rule[FIELD-PLANE:link]`, `test_no_control_in_the_suite_is_unfalsifiable`, `test_field_plane_controls_never_reach_compare_field_untyped`, and the staleness test. `run_field_plane_controls()` excerpt: `FIELD-PLANE:link fail True rule 'shape' -> fail via TOTAL-ACCOUNTING -- SEEDED DEFECT DID NOT FAIL THE RUN` (other three stay green). Cycle 13 had only the staleness test fail. Scratch discarded; branch unmutated.
3. **CmCell crash.** Root cause is NOT `sda.get_StringProp` (that works: 9 chars, 2 runs; stored type String(13), flid 11001 resolves on CmCell; value non-null `'Matches <U+FFFC>'`; typed `ICmCell.Contents` returns the same ITsString). The crash is in the run properties: run 1 is an ORC whose `ktptObjectData` (tpt 6) value is binary GUID bytes in UTF-16 units with an unpaired surrogate. pythonnet cannot marshal it; `props.GetStrProp(i)` (string + out tpt) dies with an uncatchable NullReferenceException, `GetStrPropValue` raises a catchable UnicodeDecodeError. Fix (`field_reader.py`, commit 94715ad): new `lcm_str_prop` calls `GetStrProp` via reflection (catchable, out tpt filled); tpt 6 is rendered from `TsStringUtils.GetGuidFromProps` as `odt3:<guid>` (decodable or not, so one link never renders two ways); any other undecodable property raises `FieldReaderError` (no skip). `str_prop` threaded through `ts_to_value`/`string_to_value`/`render_text_props`; `from_project` injects it. Fake tests: reader never calls the direct call (a BaseException-raising fake), plus 5 `lcm_str_prop` cases over a fake CLR. **Proof:** child-process `classes=None` gather of Mini: 65 classes, 15142 objects, 0 unreadable, 27 s, `CmCell` present; the CmCell object reads as `Contents {'en': 'Matches <ORC>[s6=odt3:56de9b1a-...]'}`.
4. **OwnerPlacement.** Caveat in `field_reader.py` module docstring (derived-key section). `tasks.md` T035 PREREQUISITE note added on main (60bb7ba).
5. **Inline ws.** Comment in `ts_to_value` (WS-MAPPING CAVEAT) and `_props_items`. `fieldplane.py`: `NOT_COMPARED_INLINE_WS`, `ws_mapping_is_identity`, `inline_ws_ok` on `compare_field`; the comparator computes it from `ws_mapping_mode` (full only) plus an identity mapping, and `build_field_plane` passes the mode. Under default-vernacular or any non-identity mapping a text/multistring value with `ws=`/`baseWs=` is refused (counted in `refusal_reasons`, `payload_equal` returns None). 5 tests.
6. **P2s.** Probe body deleted, stub kept; I also deleted its now-unpaired `_open_readonly` (it broke `test_038_stale_lock::test_no_debug_driver_opens_without_a_paired_close`, fixed in 6e91bcc). `test_035_compare.py` ParseIsCurrent label FR-061 -> FR-053 with note. `field_dispatch.py` follow-up in tasks.md. Not changed: roster entry `StTxtPara.ParseIsCurrent` still says `"fr": "FR-061"` (contract edit, flag for lead).

## 7. Suite reconciliation
Cycle 12's command is not recorded in its report (only "6882 passed / 148 skipped"); I could not reproduce those counts under any selection I tried, so treat it as unverified. `-m "not integration"` (CI's selection) collects 6996 and is green.

| Command (`python -m pytest tests/ -q -p no:cacheprovider`) | passed | failed | skipped |
|---|---|---|---|
| branch 6e91bcc | 7080 | 3 | 304 (13 xfailed) |
| origin/main 60bb7ba (detached, `D:/Github/_Projects/_LEX/GramTrans-main-check`, removed) | 7014 | 3 | 304 (13 xfailed) |

Failing node IDs, identical on both sides (subset gate PASSES):
- `tests/integration/test_038_no_silent_skips.py::TestTheBucketVocabularyIsClosed::test_every_report_field_is_classified`
- `tests/integration/test_phase3c_affixes_stems_e2e.py::test_us2_slots_templates_171`
- `tests/integration/test_phase3c_affixes_stems_e2e.py::test_us2_171_unbound_count_matches_phase0`

Caveats: one earlier branch run died with a Windows access violation inside `FLExInitialize` (`test_object_census.py`), not reproduced on two reruns (likely another session's FieldWorks init). An intermediate run showed a 4th failure (the stale-lock test) caused by my probe edit, since fixed. Both runs import `gramtrans` from the main checkout's `src`.

CI: `regression.yml` runs `check_suite_baseline.py`, which runs `pytest -m "not integration"`. All three failing files carry `pytestmark = pytest.mark.integration`, so CI deselects them; `known-failures.txt` untouched.

Coverage by #290-#294: `git log -S deferred_link_failures` -> 6f1d05a (#290/#296) added the three RunReport fields and 475dee6 (#291/#297) migrated slots. None of #290-#294 (all closed) mentions the 038 bucket vocabulary or those e2e tests, so neither failure group is covered.

### DRAFT issue (not filed)
**Title:** Integration tests red since deferred_links (#282): 038 bucket vocabulary and 17.1 slot e2e
**Body:** Three `tests/integration` tests fail on `main` (60bb7ba) and every branch; CI hides them via `-m "not integration"`.
1. `test_038_no_silent_skips.py::TestTheBucketVocabularyIsClosed::test_every_report_field_is_classified`: RunReport gained `deferred_links`, `deferred_link_results`, `deferred_link_failures` (6f1d05a, #290) with no entry in `REPORT_FIELD_ROLES`. Classify them (failures are dropped-with-reason or a new bucket; results/links are bookkeeping) and decide how deferred-link failures reach the four-bucket invariant.
2. `test_phase3c_affixes_stems_e2e.py::test_us2_slots_templates_171` ("expected 12 MSA-slot wires, got 0") and `::test_us2_171_unbound_count_matches_phase0`: likely stale after 17.1 slots moved behind `deferred_links` (475dee6, #291); the test reads the retired path. Repoint to `RunReport.deferred_link_results` or confirm a real regression of 0 wires.
Acceptance: all three green under `pytest tests/integration`; no `known-failures.txt` entry.
