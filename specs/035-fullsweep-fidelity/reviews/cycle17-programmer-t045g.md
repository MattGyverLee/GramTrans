# Cycle 17 -- T045g engine-gap ledger (FR-194), programmer report

Branch `035-engine-gap-ledger`, head `f1c02d65` (pushed; feature commit `533b9b5`, re-record commit `f1c02d6`). Worktree ff-merged to origin/main 7eff3bc first. Not merged to main. Offline only; no live LCM, no real `gh`.

## Files (branch vs main; insertions)
- NEW `debug/fullsweep/ledger.py` (~390): loader, refusals, exact matcher, projects scope, R5 join, normalizer, signature refusal, issue gate, `finalize_verdict`.
- NEW `debug/fullsweep/issue_state.py` (~75): fail-closed `check_issue`.
- NEW `specs/035-fullsweep-fidelity/contracts/engine-gap-ledger.json` (6 lines, `entries: []`); `rosters.md` +40 (new section 9, schema).
- `compare.py` +30, `fieldplane.py` +52, `census.py` +~15, `artifact.py` +6 (`engine_gap_ledger` field), `run_fullcopy_sweep.py` +54.
- `contracts/negative-controls.json` 4 hash lines.
- NEW `tests/unit/test_035_t045g_ledger.py` (~630, 128 tests).
- Nothing under `src/`; `census.py` in Lib, WS mapping untouched; no seeded entry.

## Consumption design (BLOCKER a)
New bucket `ledger_explained_engine_gap` in `ACCOUNTING_BUCKETS`, plus a ledger-aware third outcome: `payload_equal` returns `compare.LedgerExplained(entry_ids)` (FALSY on purpose, so any caller unaware of it reads "unequal" = fail-safe unaccounted) when every finding on the object is ledger-covered; `reconcile_objects` checks `isinstance(..., LedgerExplained)` first. Why a new bucket and not reuse: `transferred_equal_payload`/`already_present` assert equal payloads (false), `dropped_allowlisted_within_cap` is the loss allowlist (FR-194 says distinct). Findings stay published; covered/refused rows carry `row["ledger"] = {entry_id, consumed, no_drop_reason, joined_reasons, refused}`. One uncovered finding keeps the object unaccounted (tested). Only ELIGIBLE findings are coverable: `subtype == absent-from-target`, or a link with empty target (single predicate `ledger.is_ledger_eligible`, shared by comparator and census); order/ws/wrong-value are never covered (protects #305/#306 from masking). No counters-shape change.

## Normalizer (`ledger.normalize_field_name`, isolated)
Strip a trailing OA|OS|OC|RA|RS|RC when preceded by `[a-z0-9]` on a plain identifier: TypeRA->Type, CategoryRA->Category, MorphTypeRA->MorphType, MorphRA->Morph, SenseRA->Sense, MsaRA->Msa, AnalysesRS->Analyses, InflTypeRA->InflType, VariantEntryTypesRS->VariantEntryTypes, FeaturesOA->Features, MembersOC->Members; `Form`->`Form`. Both sides are normalized in the join. Returns None (never "no record") for UNMAPPED forms, which then join on owner_guid alone (over-refusal is loud, under-refusal silent):
- synthetic: `verdict` (146 live), `Create`, `AppendSentence`, `create_in_target`, `activate_in_target`, `filename`
- compound/prose: `FeaturesOA.FeatureSpecsOC`, `ReferenceFormsOC.FeatureSpecsOC`, `StrucDescOS/RightHandSidesOS`, `AffixTemplatesOS.`+seq_name, `(scalar UPDATE ...`, `(owned-collection enrichment ...`
- dynamic (`field_name=field_name|spec.field_name|key|accessor|rs_attr|strat_attr|seq_name|piece.name|...`): not statically resolvable.
Probe facts applied: owner_kind never trusted (join on lowercased owner_guid only); item-less drops are kept (raw records, not `DropRecord`); `verdict` is tested as an owner-fallback refusal. Not claimed: any MoAffixProcess result (0 objects in Ejagham Mini). Residual risk: MorphRA/SenseRA/MsaRA normalize to Morph/Sense/Msa; the probe says these join the reader names, but I could not verify offline (e.g. MsaRA vs MorphoSyntaxAnalysis) -- a one-line alias correction may be needed.

## ALLOWLIST_INVALID (exit 8) wiring sites (`run_fullcopy_sweep.py`)
1. `run_one_project` early gate (before `capture_fingerprint`/try/finally, so no DB touch and no VACUOUS guards): catches `LossAllowlistInvalid` (previously exit 1), `LedgerInvalid` (load, bad entry, wildcard, issue closed OR unverifiable, distinct messages); writes an ALLOWLIST_INVALID artifact (verdict, exit 8, reason) and returns. `main`'s `_cmd_project` already returns `artifact.exit_code`.
2. After the verdict call: `allowlist_consumed = bool(allowlist_matcher.counts) or ledger_matcher.any_consumed()`, then `finalize_verdict` = `most_severe([v, "ALLOWLIST_INVALID"])` for stale (only if the field plane ran, so a dead plane stays VACUOUS) or signature-refused entries. No new token/guard. `issue_checker` and `ledger_entries` are injectable params like `allowlist_matcher`.
Empty ledger: `verify_issues` makes no call (spy test; also for fully out-of-scope ledgers).

## Negative controls
Re-recorded with `python debug/run_fullcopy_sweep.py negative-controls`: 19 guards, all "ok ... (fail)", "[OK] every guard was demonstrated capable of failing". `git diff`: only the 4 FIELD-PLANE `guard_module_hash` lines changed (guards.py untouched). Existing control/staleness tests pass in the runs below.

## Tests (cwd = worktree)
- (a) `python -m pytest tests/unit/test_035_t045g_ledger.py -q -p no:cacheprovider`: 128 passed.
- (b) `python -m pytest tests/unit -q -p no:cacheprovider -k 035`: 1341 passed, 2 skipped, 5121 deselected.
- (c) `python -m pytest tests/ -q -p no:cacheprovider -m "not integration and not requires_live_project"`: 7029 passed, 148 skipped, 340 deselected, 13 xfailed; 0 failures (no pre-existing-failure comparison needed). Skips are existing auto-skips; I ran nothing live.
Covered: refusals, exact/no-pattern, projects scope, stale->exit 8, normalizer table + live forms, EBS-001 `#\d+` through the join, no-reason flag, empty-ledger spy, closed vs unverifiable, end-to-end real `reconcile_objects` -> `guard_total_accounting` pass -> PASS_WITH_ALLOWLIST exit 0 (fixture entries), partly-covered stays unaccounted, invalid loss-allowlist exits 8 via real `run_one_project`.

## Deviations / open risks
- "End to end" uses real comparator + `reconcile_objects` + the real TOTAL-ACCOUNTING guard + `verdict_for_guard_results` + `finalize_verdict`; the full double-move loop needs a live project and was not run. The `run_one_project` tests exercise only the exit-8 early gate.
- Census: `lost_by_field` is restricted to ledger-eligible findings ONLY when a ledger with entries is attached (the default `lost_fields_by_class` is unfiltered, so existing pins are unchanged; none of the two "unseeded" pins needed edits). No previous-run sets exist to plumb, so `previous_lost`/`previous_ledger_covered` are not passed (growth vs {}).
- With the verdict call now passing an explicit flag, a run with nothing consumed reports CLEAN_PASS (previously the default `None` gave PASS_WITH_ALLOWLIST), as the brief specified.
- Signature refusal also yields ALLOWLIST_INVALID (entry refused) on top of the NO-ENGINE-BUG guard; a refused match counts as a match (not stale).
- `assert_allowlist_respects_floor` is not applied to ledger classes (an out-of-scope class entry would simply go stale).
- Issue refs default to repo MattGyverLee/GramTrans; `gh` is passed `--repo`.
