*Saved verbatim by the main session from the Explore agent's returned report (read-only T045g readiness map, run in parallel with the cycle-15 live re-pilot at the user's request for an agent swarm).*

Summary: T045g has two blockers that its task text does not mention. (1) A ledger-covered field finding still fails TOTAL-ACCOUNTING, so passing `allowlist_consumed` at the verdict call can never produce PASS_WITH_ALLOWLIST. (2) The R5 (class, field, guid) drop join fails open, because the drop records carry no class and their field names are LCM accessor names.
Nothing emits ALLOWLIST_INVALID today, and no GitHub checker exists. Of the evidence questions, only "Target Equivalent" is a per-field ledger candidate, and it may simply be a bug to fix.

All paths below are under D:/Github/_Projects/_LEX/GramTrans-035-engine-gap-ledger.

**1. The loss stream T045g would consume**
- `FieldPlaneComparator._finding_row` (debug/fullsweep/fieldplane.py:925-943) produces rows with the keys {phase, class, category, field, source_value, target_value, verdict, kind, subtype, guid, detail}. `guid` is the source owner. The comparison's `reason` is dropped from the row.
- Per-field counters are at :892-923 and :1029-1033.
- `lost_fields_by_class` (debug/fullsweep/census.py:436-446) counts any field with findings > 0 as lost, not just `SUB_ABSENT` (fieldplane.py:445). On the cycle-13 pilot that puts the 4,625 unmapped-ws, 2,174 order and 145 OwnerPlacement findings into `lost_by_field`.
- "unseeded" comes from census.py:433, :467-474. It appears because run_fullcopy_sweep.py:761 calls `comparator.field_loss_block()` with no kwargs, so `ledger_covered`, `previous_lost` and `previous_ledger_covered` are all unset. Lost-set growth is therefore always measured against {}.
- Minimal change: add a ledger-eligibility filter on kind/subtype, pass `ledger_covered=` (and the previous run's sets) through :761, and keep "unseeded" only when the ledger has no entries.

**2. Verdict wiring**
- The only production caller is still unwired: run_fullcopy_sweep.py:1354 calls `verdict_for_guard_results(guard_results)` with no `allowlist_consumed`.
- **Blocker.** Any field finding makes `payload_equal` return False (fieldplane.py:1008-1010). The object then lands in the `unaccounted` bucket as `present-but-payload-compared-unequal` (compare.py:291-294), which fails TOTAL-ACCOUNTING (guards.py:465). The comment at guards.py:1359-1366 confirms this. Consumption must therefore happen inside `_record`/`payload_equal`, and the finding must still be published (FR-194). That needs either a new explaining detail or bucket in `ACCOUNTING_BUCKETS` (compare.py:62) or a ledger-aware three-valued result.
- Define "consumed" as `allowlist_matcher.counts` non-empty OR any ledger entry consumed. Passing an explicit False changes production output to CLEAN_PASS; no test asserts PASS_WITH_ALLOWLIST on `run_one_project` output.
- **ALLOWLIST_INVALID (exit 8) is emitted nowhere.** `LossAllowlistInvalid` is raised at :1039-1040, before the try at :1059. The worker only catches safety errors (:1502), and `main()` (:1750) has no catch, so an invalid allowlist exits 1, the same code as UNEXPLAINED_LOSS. For the ledger:
  - Catch load, issue-check and invalid-entry failures near :1036-1050 and write an ALLOWLIST_INVALID artifact.
  - Stale entries are known only after matching, so after :1354 set `verdict = most_severe([v, "ALLOWLIST_INVALID"])`.
- This adds no token and no guard, so these pins stay intact: verdict.py:52 and :72; test_035_verdict_order.py:88, :119, :152, :162; test_035_verdict_assignment.py:129, :133, :225-272.

**3. Engine-bug signature join: not implementable as built**
- `DropRecord` (debug/fullsweep/moves.py:143-158) has no class field.
- `drop_records_from_artifact` (run_fullcopy_sweep.py:279-304) discards `owner_kind` and skips drops with no item.
- Field names don't match. Engine drops use accessor names ("TypeRA", "FeaturesRS"; about 108 sites in src/gramtrans/Lib). The reader uses `GetFieldName`, which returns bare names and user labels for custom fields (field_reader.py:543).
- As a result every loss would read as "no drop record, ledger-eligible", and signature refusal would never fire.
- Proposed data path: read the raw `artifact.drops[first|second].records` (artifact.py:233-241), join `owner_guid == finding.guid` on a normalized field name, and keep the reason. The suffix map at field_dispatch.py:390 could be reused, but that module is slated for removal.
- Not verified live: I did not compare a real engine drop's `field_name` with the reader's name for the same field.

**4. Issue-open checker**
- None exists; the only subprocess precedent is the git call at artifact.py:23.
- Smallest seam: new module `debug/fullsweep/issue_state.py` with `check_issue(ref) -> IssueState(state: open|closed|unverifiable, checked_at, detail)`. It would wrap `gh issue view N --json state` with a timeout and map every failure to "unverifiable".
- Inject it into `run_one_project` the same way as `allowlist_matcher` (:905).
- Tests: a dict-backed fake, plus a spy that raises if called on an empty ledger.

**5. Reusable allowlist.py pieces (all still valid post-T045i)**
- `pattern_offenders` :82. Risk: applied to class/field strings, it could refuse custom-field labels containing "(" or "?".
- The `from_json` required/non-null checks :108-187, the duplicate-id and missing-file checks :204-238, and `counts`.
- `hits()` (:305-323) omits entries with zero matches, so stale detection needs the entries minus `counts`.

**6. Evidence questions**
- **CmDomainQ** (7,938, disjoint GUIDs; cycle10-verification.md:36-39): an object-plane absence and a census-scope / natural-key ruling. Not a ledger candidate.
- **CmPerson**: GUIDs are identical, so it is a census-scope ruling only.
- **MoAffixProcess**: if 13->0 still holds, it is also object-plane, and R2's "belongs on the FR-194 ledger" is a category error. The create path is confirmed at categories.py:11487/:11527. Re-measure before anything else.
- **"Target Equivalent" 27/250 LOST**: the only real per-field candidate. However, the 016 value-fill was never asserted (STATUS.md:3288-3291), so this may be a bug to fix. Two more problems:
  - It is a per-project custom field, so without a `projects` field the entry goes stale, and the run is invalidated, in every other project.
  - The pilot was a scratchpad cmp.py, not a tracked sweep artifact, so it cannot be cited as evidence.
- **OwnerPlacement**: never seed. These are false positives, and an entry would go stale once the owner rule lands. Out of T045g; this is the T035 prerequisite (tasks.md:1709-1717).

**7. Proposed T045g files**
- `contracts/engine-gap-ledger.json`: new, empty, about 10 lines.
- `debug/fullsweep/ledger.py`: new, about 250 lines (loader, exact match, R5 join, stale check, hits).
- `debug/fullsweep/issue_state.py`: new, about 60 lines.
- `fieldplane.py`: about 40 lines (consumption in `_record`/`payload_equal`).
- `compare.py`: about 15 lines (explaining detail or bucket).
- `census.py`: about 10 lines.
- `run_fullcopy_sweep.py`: about 60 lines (load, drop join, :761, :1354, ALLOWLIST_INVALID).
- `contracts/negative-controls.json`: re-record. Touching guards.py, compare.py or fieldplane.py changes the control hashes (guards.py:206-229, :1350-1356); otherwise the guards go not-evaluated and the run is VACUOUS.

**Tests:** new `tests/unit/test_035_t045g_ledger.py`, about 350 lines:
- loader refusals;
- exact match with no patterns;
- stale entry -> ALLOWLIST_INVALID;
- signature refusal via the join, including EBS-001 "#\d+";
- no-reason flag;
- empty ledger makes no call (spy);
- unverifiable vs closed messages;
- consumed -> PASS_WITH_ALLOWLIST end to end through TOTAL-ACCOUNTING;
- invalid allowlist exits 8, not 1.

Update the "unseeded" pins at test_035_t045i_field_reader.py:425-444 and test_035_artifact_field_plane.py:270.

**Stale text in T045g**
- `:1277` is now :1354.
- Cycle-7 item 6 (`:963-965` / `:1115`) is now :1038-1040 / :1186-1191.
- Item 10's `engine_omitted` is gone, and its fieldplane line numbers are stale.
- "Seeding blocked until T045d" now means T045i.
- "Wiring `allowlist_consumed` caps the verdict" is insufficient (see 2).
- The R5 join, as written, assumes class and normalized field data that the drop records do not carry (see 3).
- `allowlist.py` "or a new module": recommend the new module.
- A `projects` scope for entries is undecided.
