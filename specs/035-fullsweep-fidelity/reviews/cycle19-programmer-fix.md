# Cycle 19 -- programmer fix round, T045g (branch 035-engine-gap-ledger)

Issue: MattGyverLee/GramTrans#308 (bug, needs-triage). Commits: C1 `d7ff5c0` (Fixes #308), C2 `b1e6545` (branch head, pushed, == origin).

## Commit 1 (P0, harness only, also on main)
Changed (line ranges are in the new file):
- `debug/run_fullcopy_sweep.py`: new `out_of_scope_predicate(floor)` 503-537; `reconcile_project_objects` gains and forwards `out_of_scope` 549-565; floor kept as `coverage_floor` 1121-1123; predicate passed to the reconciler 1270.
- `debug/fullsweep/compare.py`: 247 (hook type), 283-294. Hook may return True or a reason string. Detail is now "listed, not compared (floor list: X); present in the target by identity | absent from the target".
- `specs/035-fullsweep-fidelity/contracts/negative-controls.json`: re-recorded (compare.py is a field-plane control module).
- `tests/unit/test_035_c19_reconcile_out_of_scope.py` (new): P0 driver test lines ~165-250.
- `_require_in_scope` and `payload_equal` untouched (a test pins the refusal).

Red/green: the driver test (real `run_one_project`, real `FieldPlaneComparator`, CmAgentEvaluation matched by identity both sides, no new kwargs) run on `f1c02d6` in a detached throwaway worktree fails with `OutOfScopeClassError ... 'CmAgentEvaluation'`; the same file passes with the fix (7/7). Scratch worktrees removed.
Cherry-pick check: `git cherry-pick --no-commit d7ff5c0` onto origin/main applies code and test cleanly. Only `negative-controls.json` conflicts (branch-specific hashes). Resolve by taking main's file and re-running `negative-controls`; then 107 related tests pass.

Unrostered-class finding: a class on no floor list yields CONTRADICTION_CLASS_NOT_ON_FLOOR, but nothing in verdict.py, guards.py or artifact.py reads `contradictions`/`reports_clean` (it only lowers the coverage block's `reports_clean`). It does NOT give a non-pass verdict, so the predicate fails loudly (`HarnessError`, "not on the coverage floor"); tested through the driver and by a grep-pin on those three modules.

Drop-guard finding: `consumed_drops` in `reconcile_objects` is written and never read; no unconsumed/orphan-drop guard exists. A driver test adds a drop whose item is an OUT object and shows counts and all guard results are unchanged. A loss-allowlist entry that formerly matched an absent OUT object's drop is simply no longer consumed (CLEAN_PASS instead of PASS_WITH_ALLOWLIST at worst; never a failure).
Bucket readers checked: accounting `counts`/`total`, TOTAL-ACCOUNTING (reads only `unaccounted`), `as_dict`; `assert_exactly_one_bucket_each` is exercised.

## Commit 2 (QC)
- `debug/fullsweep/census.py` 37-43, 447-452, 486-491: `lost_by_field` never filtered; new `lost_ledger_eligible_by_field`; docstring fixed.
- `debug/fullsweep/fieldplane.py` 1071-1073 (docstring).
- `debug/fullsweep/ledger.py` 354-364 (stale labels), 372-375 (`covered_by_class` docstring), 384-398 (`as_dict(field_plane_ran)`).
- `debug/fullsweep/verdict.py` 171-178 (docstring).
- `debug/run_fullcopy_sweep.py` 1438-1445: passes `field_plane_ran` to `as_dict`/`invalidations`.
- `tests/unit/test_035_t045g_ledger.py` 550-586: masking test reversed; wrong-value/ws losses stay visible; never "0 lost" with findings; out-of-scope-only ledger.
- `tests/unit/test_035_c19_reconcile_out_of_scope.py` ~250-414: driver tests: consumed -> PASS_WITH_ALLOWLIST; dead plane -> VACUOUS with "stale: not evaluated (field plane did not run)"; live-plane stale -> plain stale, exit 8; signature-refused -> ALLOWLIST_INVALID with all 15 guard results and the loss on the artifact.
- negative-controls.json re-recorded; the freshness tests pass.

Caveat: a fake run cannot satisfy every guard, so the ledger driver tests force all guards except TOTAL-ACCOUNTING (and COMPARISONS-PERFORMED in the dead-plane test) to pass. `_consumed`, `finalize_verdict`, the comparator and the artifact block are real.

## Tests
`python -m pytest tests/unit -q -p no:cacheprovider`: 6386 passed, 0 failed, 80 skipped, 13 xfailed. Baseline at f1c02d6 measured in this environment: 6371 passed (the cycle-18 figure 7029 was not reproducible here; same skips). Net +15 tests.
