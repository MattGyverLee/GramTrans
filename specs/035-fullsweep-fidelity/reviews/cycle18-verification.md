*Saved verbatim by the main session from lex-verification's returned report.*

# Cycle 18 -- lex-verification: T045g offline verification

T045g offline verification, branch 035-engine-gap-ledger at f1c02d6: all 8 checks PASS, no failures or discrepancies. MERGE-READY yes.

1. HEAD is f1c02d65bdb8. `git diff --stat origin/main...HEAD` shows 11 files (+1298/-22), none under src/ (debug/fullsweep/{artifact,census,compare,fieldplane,issue_state,ledger}.py, debug/run_fullcopy_sweep.py, contracts/{engine-gap-ledger,negative-controls}.json, contracts/rosters.md, tests/unit/test_035_t045g_ledger.py). `git diff 7eff3bc origin/main --stat -- debug src tests` is empty.

2. Commands and exact counts (all match the claims):
(a) `python -m pytest tests/unit/test_035_t045g_ledger.py -q -p no:cacheprovider` -> 128 passed.
(b) `python -m pytest tests/unit -q -p no:cacheprovider -k 035` -> 1341 passed, 2 skipped, 5121 deselected.
(c) `python -m pytest tests/ -q -p no:cacheprovider -m "not integration and not requires_live_project"` -> 7029 passed, 148 skipped, 13 xfailed, 0 failed, 340 deselected.

3. The normalizer table is `test_normalizer_maps_accessor_names_to_reader_names` (~lines 217-230 of tests/unit/test_035_t045g_ledger.py). It holds all 10 field forms with the exact expected mappings: CategoryRA->Category, MorphTypeRA->MorphType, MorphRA->Morph, SenseRA->Sense, MsaRA->Msa, AnalysesRS->Analyses, InflTypeRA->InflType, VariantEntryTypesRS->VariantEntryTypes, TypeRA->Type, Form->Form. `verdict`->None is in `test_normalizer_returns_none_for_unjoinable_forms`. None missing or different. It also covers extra forms such as FeaturesOA and MembersOC.

4. `DropJoinIndex.from_artifact_drops` (ledger.py ~236-244) reads the raw `drops[first|second]["records"]`. It skips a record only when `owner_guid` is empty and never looks at `item_guid`. The docstring contrasts this with `DropRecord`, whose item-less drops are skipped. `test_item_less_drop_is_still_joined` (line 269) uses a WfiGloss-style `Form` drop with no item and asserts `reasons_for(G1, "Form") == (("no item",), "field")`. `run_fullcopy_sweep.py` wires `ledger_matcher.drop_index = DropJoinIndex.from_artifact_drops(artifact.drops)`.

5. `engine-gap-ledger.json` has `"entries": []`. Its status reads "unseeded -- no entry has been reviewed and accepted yet; an empty list means 'no loss data', never 'no gaps'". `_spy_no_call` (line 63) is used at lines 333 and 338 (`verify_issues((), ...) == []`, no checker call) and at line 600 through `run_one_project`.

6. In `run_one_project` the try block that loads the allowlist and ledger and runs `verify_issues` sits before the main try/finally; the diff context shows `capture_fingerprint` after it, which I did not confirm against the full file. On `LossAllowlistInvalid` or `LedgerInvalid` it sets the verdict to ALLOWLIST_INVALID and the exit code to `exit_code_for(...)` (exit 8), then returns. `finalize_verdict` (ledger.py 383-393) returns `most_severe([v, "ALLOWLIST_INVALID"])` for refusals, or for stale entries when the field plane ran. A dead field plane stays VACUOUS, which a test covers. `git diff --stat origin/main...HEAD` on debug/fullsweep/verdict.py, debug/fullsweep/guards.py, tests/unit/test_035_verdict_order.py and tests/unit/test_035_verdict_assignment.py is empty, so there is no new token or guard.

7. I did not run the recorder. `contracts/negative-controls.json` re-recorded `guard_module_hash` on four field-plane controls (a17ec8da... -> 45c121a4...). `python -m pytest tests/unit/test_035_negative_controls.py tests/unit/test_035_t045_coverage_and_controls.py -q -p no:cacheprovider` gives 143 passed, 2 skipped. These files include `test_a_stale_control_makes_the_whole_run_vacuous` and `test_a_field_plane_controls_staleness_covers_both_its_modules`. They pass against the committed hashes, so the controls are fresh. I did not inspect the 2 skips.

8. `git diff origin/main...HEAD -S build_ws_mapping_for_mode --stat` is empty, so that function is untouched.

No files were modified, nothing was committed, and no integration or live tests were run. This was an offline verification only.
