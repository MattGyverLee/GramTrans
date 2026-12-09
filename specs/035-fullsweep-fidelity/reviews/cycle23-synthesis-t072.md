# Cycle 23 -- synthesis and merge report, T072 (identity-aware OwnerPlacement)

Branch `035-t072-ownerplacement` (cut from main `e3a8390`). Not pushed, not merged.

## Acceptance (tasks.md T072)

| Item | Status |
|---|---|
| Hermetic tests, each of 4 identity paths equal (GUID-equal, singleton, atomic chain, natural key) | MET. Pure-rule and field-level tests; natural key against a duck-typed remap and the real `IdentityRemapRecord` |
| Re-parented object is a finding | MET |
| Unresolvable owner is a finding (absent owner, no index, missing GUID, cycle, runaway chain, unresolvable ancestor) | MET |
| "OWNERPLACEMENT CAVEAT" removed or narrowed | MET. `field_reader.py` docstring: "HOW IT IS COMPARED (T072)" plus "CAVEAT -- WHAT REMAINS" (roster owners refused while the driver passes `remap_record=None`) |
| Negative controls re-recorded when hashes move | MET, twice (see below), by `run_fullcopy_sweep.py negative-controls`; 19 guards demonstrated capable of failing |

## Cycle 23 changes

* QC (lex-qc, static read): APPROVE, no P1. Follow-ups P2-2 and P2-3 were applied:
  * P2-2: `resolve_owner_identity(..., indexes_complete=True)`. When either side's
    `owner_index_unread` > 0 the singleton count is untrustworthy, so the singleton
    rule (and any chain through it) answers `unresolvable`, never equal.
    `FieldPlaneComparator` derives the flag from the sides' `cost`.
  * P2-3: test that a cyclic (unstable) answer does not poison a shared memo.
  * New tests: 2 (65 in the T072 file). Controls re-recorded again because
    `fieldplane.py` moved; only the 4 FIELD-PLANE hashes and `recorded_at` dates changed.
* Not applied (recorded): P2-1 (below), P3-1 (unmeasured owning-field type reported
  as `different-owner`, not `unresolvable`; still a finding), P3-2 (R7 reading of the
  owner index as structure-only needs a lex-domain/lead sign-off line).

## Live measurement (post-transfer) -- cycle23-verification-live.md

Ejagham Mini -> restored Target via the repo harness (Target restored from
`Target 2026-07-06 0218.fwbackup`; only Target written; FieldWorks not running).
Run used committed `7f6254c` code (before the P2-2 guard; the guard only matters when
`owner_index_unread` > 0, which was 0).

* OwnerPlacement: 4,734 comparisons. identity 4,307; atomic-owning-chain 27;
  singleton 5; unowned-on-a-side 385; refused 10 (all ReversalIndexEntry, FR-085, no
  remap record).
* OwnerPlacement findings 0 (cycle-15 pilot: 42). `owner_index_unread` 0 both sides.
* Overall artifact still failed / UNEXPLAINED_LOSS as in cycle 20 (other guards, not
  analysed here).
* Not investigated: the 385 `unowned-on-a-side` pairs. Not exercisable live: the
  natural-key basis (nothing records a remap record).

## Open items for T035 / the summary

* P2-1: a genuine re-parenting under a roster-class owner whose GUID differs is
  REFUSED (counted), not a finding, so the other fields can still pass. T035 must
  report `owner_placement.by_basis["refused"]` explicitly; non-zero refused is NOT
  "no owner defects". Live: 10.
* Investigate the 385 unowned-on-a-side pairs.
* R7 sign-off on the structural owner index.

## Gates

`pytest tests/unit -m "not integration and not requires_live_project"`: 6457 passed,
74 skipped, 6 deselected, 13 xfailed, 0 failed (the cycle-22 baseline failure
`test_034_gate_default...` did not fail in this run; it is not touched by this branch
and failed on main earlier, so treat it as environment-dependent).

## Verdict

T072 acceptance met; no open P1. Ready to merge (not merged, per instruction).
