*Saved verbatim by the main session from lex-qc's returned report.*

# Cycle 18 -- lex-qc: T045g engine-gap ledger (branch 035-engine-gap-ledger f1c02d6)

Score 82/100 -- FIX-ISSUES (no P0; one P1 on the loss section, one P1 on missing wiring tests; both small).
Static review only: I cannot run tests or git, and I did not re-verify the negative-controls.json hashes.

**Named risks**
(a) FAIL-OPEN: CLEAR, no P0.
- Every real consumer of `payload_equal` is `compare.reconcile_objects` (compare.py:309-322), reached from guards.py:1487, run_fullcopy_sweep.py:1221/1227, and the tests.
- `isinstance(equal, LedgerExplained)` is checked first (compare.py:310). Every other path goes `None`, then `not equal` to unaccounted, so an unaware caller reads it as unequal.
- Tests with `is True/False/None` (test_035_field_plane_wiring.py:342-429, test_035_t045i_cycle14_scope.py:125) use comparators with no ledger. If a ledger were attached, `is False` would fail loudly rather than pass.
- A `LedgerExplained` is returned only when `len(covered_ids) == found` (fieldplane.py:1037). A partly covered object stays unaccounted, and tests at test_035_t045g_ledger.py:443 and :511 pin that.

(b) HIDDEN LOSSES: CONFIRMED, P1.
- With a ledger that has entries, `lost_by_field` is filtered to eligible findings (fieldplane.py:1074-1080, census.py:450-452).
- Order, writing-system and wrong-value findings vanish from the published per-field loss block. This is the #305-class masking you feared.
- If all findings are ineligible, `lost_by_field` becomes `{}`, which reads as "0 lost" and violates R7. The test at test_035_t045g_ledger.py:550-559 pins the masking as desired behaviour.
- The rows remain in `value_findings` and TOTAL-ACCOUNTING still fails, so the verdict is safe. Only the loss section misleads.
- The filter also applies when every entry is out of scope for the project (`entries` non-empty, `_by_key` empty).
- The tasks.md block says to "add an eligibility filter", but R7 wins.
- Fix: keep `lost_by_field` unfiltered and add `lost_ledger_eligible_by_field` (or `lost_ineligible_by_field`). Alternatively, apply the filter only to the covered/eligible half.

(c) SIGNATURE SCOPE: mild over-reach, P2.
- FR-121 and FR-194 only say such a loss must not be dispositioned by the ledger.
- That is already met: the finding stays uncovered, the object is unaccounted, and NO-ENGINE-BUG fails, giving UNEXPLAINED_LOSS.
- Making the whole run ALLOWLIST_INVALID (`ledger.finalize_verdict`, ledger.py:392) rests on R5's "entry is refused". It is defensible, but verdict-exit-model.md:42 lists only malformed, expired, unowned, capless, over-broad or stale entries.
- It also outranks UNEXPLAINED_LOSS and hides which guard fired.
- Either document it (preferred) or drop it.

(d) STALE GATE SKIP: acceptable, with a P2 inconsistency.
- ALLOWLIST_INVALID outranks VACUOUS (verdict-exit-model.md:56-57). So the skip is not forced by the ordering; it is a measurement argument.
- With no field plane, every entry is trivially stale, which is an instrument failure and not a ledger fault.
- `"comparisons" in measured` is set only at run_fullcopy_sweep.py:732, so the skip matches a real dead plane.
- However, `invalidations()` (ledger.py:354) and artifact.py `engine_gap_ledger` still list "stale" entries while the verdict is VACUOUS.
- Mark them "stale (not evaluated: field plane did not run)".
- The skip is tested only at the unit level (test_035_t045g_ledger.py:204).

(e) CLEAN_PASS: behaviour confirmed, docs drifted (P2).
- The run_fullcopy_sweep.py:1390-1392 caller now passes an explicit bool, so nothing consumed gives CLEAN_PASS.
- quickstart.md:103-104 and verdict-exit-model.md:33 agree ("no allowlist entry consumed").
- They never mention ledger entries. verdict-exit-model.md:34 says only "VALID allowlist entry", and :42 says nothing about stale or refused ledger entries.
- Stale text: the verdict.py:170-178 docstring still says the only call site supplies None.
- Stale text: the census.py:37 module docstring says the ledger "does not exist yet".

(f) "Unseeded" pins: still meaningful, but narrower.
- Both (test_035_t045i_field_reader.py:425-444, test_035_artifact_field_plane.py:259-270) pin the pure census/artifact defaults, which production still reaches for an unmeasured or empty ledger.
- The wired path is pinned only by test_035_t045g_ledger.py:540.
- Task text asked to "update" them; leaving them is fine, since the contract (None gives "unseeded") is unchanged.
- Tighten: the pin at test_035_artifact_field_plane.py:269 should also say a measured empty ledger is not `{}`.

(g) issue_state.py: PASS.
- Every failure path maps to `unverifiable`: bad ref (issue_state.py:51), non-zero exit (:61), and a blanket `except Exception` (:68) covering timeout, missing gh, OSError and bad JSON.
- The `{}`, `[]` and unknown-state cases also map to `unverifiable` (:75).
- `verify_issues` (ledger.py:196-202) gives "CLOSED" and "UNVERIFIABLE ... not closed" distinct messages. Both raise, giving exit 8.
- Parametrized tests at test_035_t045g_ledger.py:368-380 and :614 cover this.
- An empty or out-of-scope-only ledger makes no call (ledger.py:187).

**P1 (second)**
- The run_one_project wiring is untested end to end: `_consumed`, `finalize_verdict(..., field_plane_ran=...)` and the artifact `engine_gap_ledger` block (run_fullcopy_sweep.py:1390-1401).
- The "end to end" tests (test_035_t045g_ledger.py:486-533) use a hand-built `_verdict_for` helper. Only the setup-failure exit-8 paths (:596-629) go through the driver.
- A drift in the driver, for example dropping `ledger_matcher.any_consumed()`, would pass every test.
- Add one driver-level test: fixture ledger plus a fake gather gives PASS_WITH_ALLOWLIST. Add another for no-entry or dead plane giving VACUOUS.

**P2 (further)**
- Nothing verifies the FR-194 evidence field beyond non-empty (ledger.py:130-134), so a bogus artifact name loads.
- `covered_by_class` docstring (ledger.py:363) says None for "no in-scope entries", but the code returns None only for no entries.
- `previous_lost` and `previous_ledger_covered` are never passed in production (run_fullcopy_sweep.py:767), so growth is always measured against an empty set. The tasks.md block asked to "pass previous sets".
- `consumed` is incremented even when the object stays unaccounted through another finding. This is harmless but can wrongly yield PASS_WITH_ALLOWLIST wording in a failing run.

**ACCEPTANCE TABLE**
| Bullet | Status | Evidence |
|---|---|---|
| Tracked contract, ships empty | met | engine-gap-ledger.json; test_035_t045g_ledger.py:71 |
| Loader refusals | met | ledger.py:117-177; tests :86-150 |
| Exact (class, field), no pattern | met | ledger.py:94, :322; tests :129, :164 |
| Evidence + open-issue check (FR-119) | partly met | issue check yes (ledger.py:180); evidence presence only (P2) |
| Stale gives invalid | met, with caveat | ledger.py:392; caveat (d) |
| Signature refusal (FR-121) | met | ledger.py:326-336; over-reach (c) |
| Verdict wiring, consumed gives PASS_WITH_ALLOWLIST | met in code, driver path untested | run_fullcopy_sweep.py:1390; P1 |
| R5 join and normalizer, no-reason flag | met | ledger.py:55-79, :220-258, :337-339; tests :217-330 |
| R6 fail-closed, distinct messages, empty = no call | met | issue_state.py; ledger.py:180-205; tests :332-386 |
| R7 markers, never "0 lost" | not met when entries exist | fieldplane.py:1074-1080; P1 (b) |
| Blocker (a), consumption in the comparator, finding still published | met | fieldplane.py:1019-1041; compare.py:310 |
| ALLOWLIST_INVALID exit 8 for allowlist and ledger load | met | run_fullcopy_sweep.py:1046-1070; tests :596-629 |
| `projects` scope | met | ledger.py:114, :144-148; tests :172-190 |
| Census eligibility filter and `ledger_covered` | met, but over-filters | census.py:436-492; P1 (b) |
| Re-record negative-controls.json | claimed, not verified | rerun the controls test |
| "Update the unseeded pins" | re-homed | (f) |
| Seeding, CmDomainQ/CmPerson, FR-178 fifth control | re-homed (T073 and T071) | tasks.md:1244-1252 |
| MoAffixProcess re-measure | re-homed to the corpus sweep | tasks.md:1232 |

Merge after fixing the P1 (b) filter and adding the P1 driver test. The P2 items can be follow-ups, except the doc drift in (e), which should land with the merge.
