# Cycle 15 programmer P2 closeout (T045i)

Branch `035-engine-gap-ledger`, new head **6f11f93** (pushed, from 6e91bcc). No src/ or debug/ change; no project opened.

## Items
1. **Roster label.** `contracts/expected-divergent.json` StTxtPara.ParseIsCurrent `fr` changed FR-061 -> FR-053, matching the test map in test_035_compare.py. Caveat: FR-053 (roster is its own tracked artifact; entries are roster-enumerated) is the only fit available, since FR-061 governs HomographNumber only and FR-065 limits flag grounds to FR-054..064. The test map itself notes there is no dedicated FR. The `rationale` text still says "FR-061 analogue"; left as-is (accurate). negative-controls.json hashes cover only the guard module, not this roster, so no re-record was needed.
2. **Fallback test.** `test_decodable_object_data_with_no_typed_guid_falls_back_to_the_plain_value` (test_035_t045i_field_reader.py), using the existing fake_clr and _ReflectedProps fakes. Covers field_reader.py:327-329.
3. **QC P2-1 coverage.** NOT a defect. `test_an_in_class_absent_from_the_enumeration_is_not_measured_never_compared` (test_035_field_plane_wiring.py) shows a class absent from the enumeration has no census values or coverage, is not unreadable, and classify_coverage places it in never_attempted / not-evaluated / class-missing-from-corpus-survey, never clean or compared.

## Files changed
- specs/035-fullsweep-fidelity/contracts/expected-divergent.json
- tests/unit/test_035_t045i_field_reader.py
- tests/unit/test_035_field_plane_wiring.py

## Tests
- `python -m pytest tests/unit/test_035_t045i_field_reader.py tests/unit/test_035_field_plane_wiring.py tests/unit/test_035_compare.py -q -p no:cacheprovider`: 238 passed.
- `python -m pytest tests -m "not integration and not requires_live_project" -q -p no:cacheprovider`: 6901 passed, 148 skipped, 340 deselected, 13 xfailed.
