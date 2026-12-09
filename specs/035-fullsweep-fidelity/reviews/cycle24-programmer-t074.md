# Cycle 24 -- T074 artifact observability (harness only)

Branch 035-t074-artifact-observability, based on main 0187cca.

## Changed
- (a) `compare.ObjectAccounting.out_of_scope_split()`; `accounting.out_of_scope` = per OUT class
  `{count, floor_list, reason, present_in_target, absent_from_target}` (`reason` added by
  `run_fullcopy_sweep.annotate_out_of_scope_reasons`). Documented in contracts/artifact-schema.md.
- (b) `fieldplane.FieldPlaneComparator.field_loss_block` publishes `lost_ledger_eligible_by_field`
  = "unseeded" when no ledger is seeded (done in fieldplane.py, NOT debug/fullsweep/census.py,
  to stay clear of T073).
- (c) `run_fullcopy_sweep.failure_reason`: names findings (with count) and/or idempotency divergence.
- (d) Unlisted-class up-front failure sets verdict HARNESS_ERROR / exit_code 5; QC P1 fix: the
  single-project command now catches HarnessError and returns that exit code (was a traceback, exit 1).
- (e) Mini-65 driver test asserts status, verdict and exit_code == exit_code_for(verdict).
- (f) `survey_class_presence.py --check` (ignores generated_at and root; writes nothing).
- (g) Comment on `unlisted_source_classes`.
- No edits to census.py (either) or coverage-floor.json.

## Verification
- Unit gate: 6466 passed, 74 skipped, 13 xfailed, 0 failed.
- Negative controls re-recorded (FIELD-PLANE:* hashes moved with fieldplane.py); all guards still fail.
- `survey_class_presence.py --check` against the live corpus (read-only): OK.
- T074 left UNTICKED in tasks.md because acceptance requires the live run below.
- NOT VERIFIED: live CLI `project` run showing the OUT split and the "unseeded" key. It restores and
  transfers into Target (a write), so it was not run. Later, with Target free:
  `python debug/run_fullcopy_sweep.py project "Ejagham Mini" --target Target --intent diagnostic`
  then read `accounting.out_of_scope` and `census.field_loss.lost_ledger_eligible_by_field`
  in the artifact (confirm the exact flags with `--help`).

## QC (lex-qc): no P0. P1 (artifact exit 5 vs process exit 1) FIXED with a test.
Open P2s, deferred: failure_reason's harness_error branch is unreachable today (kept as a safe
fallback); sibling HarnessError raises (backstop check, idempotency) do not set an explicit
HARNESS_ERROR verdict at the raise site (the finally block derives one; process exit now 5);
assert_object_plane_only checks top-level keys only.
