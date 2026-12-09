# Cycle 23 live verification: T072 OwnerPlacement, post-transfer (Ejagham Mini -> Target)

Branch 035-t072-ownerplacement, HEAD 7f6254c. Not committed.

## Verdict: MEASURED (post-transfer, live). OwnerPlacement: 0 findings, 10 refusals, 0 unread owners.

## What was run
- FieldWorks not running (tasklist empty) before and after. Only Ejagham Mini (read) and Target (write) opened.
- flexicon imported from D:\Github\_Projects\_LEX\flexicon (preflight MATCH, exit 0).
- Command (scratch dir S = C:\Users\thoua\AppData\Local\Temp\c23-live, outside the git tree):
  `FLEXLIBS_REQUIRE_LIVE=1 python debug/run_fullcopy_sweep.py --artifacts-dir S/artifacts --runtime-dir S/runtime project --source "Ejagham Mini" --target Target --backup "backups/Target 2026-07-06 0218.fwbackup" --baseline-sha256 41bc18b3...0995 --intent baseline --exclude-categories "" --diagnostic-level normal --ws-mapping-mode full`
  (same invocation as cycles 19/20). The harness restores Target from the backup itself (sha256 verified equal to the pinned 41bc18b3...), runs transfer 1, census, transfer 2, census, then restore_final.
- Process exit 1; artifact status "failed", verdict UNEXPLAINED_LOSS, phase_reached restore_final, all 7 phases completed, errors []. As in cycle 20 this is the expected unresolved-findings verdict (20,780 findings overall), not a crash.
- Artifact: S/artifacts/Ejagham Mini.json (20.6 MB); logs S/cli.log, S/preflight.log.

## OwnerPlacement results (artifact `comparisons.owner_placement`)
- Comparisons: 4,734; distinct owner pairs 1,334.
- by_basis: identity 4,307; atomic-owning-chain 27; singleton 5; unowned-on-a-side 385; refused 10.
- Findings: 0. No finding in `findings` mentions OwnerPlacement; every per-class OwnerPlacement entry shows findings 0.
- Refusals: 10, all ReversalIndexEntry, reason FR-085 (owner class is on the natural-key roster and this run produced no identity-remap record, so the placement is left unclassified).
- owner_index_unread: 0 on both sides (census.cost and field_plane cost). Index objects: source 15,142 (all), target 13,136 (all, post-transfer).
- Cycle-15 comparison: 42 residue findings -> 0 findings now (plus 10 explicit refusals). 

## Caveats
- The 385 "unowned-on-a-side" comparisons are a basis I did not break down by class or investigate; they were not counted as findings. Worth a look by QC to confirm that basis is intended rather than a hole.
- Basis counts differ from the pre-transfer probe (18 non-GUID passes) because this run compares the post-transfer target (13,136 objects) and is not directly comparable to either number.
- Concurrent edits: while this run was in progress another session modified debug/fullsweep/fieldplane.py and identity.py (the "indexes_complete" guard), tests/unit/test_035_t072_owner_placement.py and negative-controls.json (mtimes 11:42:49-11:43:05, after my processes had imported code at ~11:41). My run therefore executed the committed 7f6254c code, NOT the working-tree edits. The edits only change behaviour when owner_index_unread > 0, which was 0, so the measured result should hold for them, but this was not itself run against them. I made no changes to the tree.
- Non-OwnerPlacement results (other guards, 20,780 findings, idempotency divergence) were not analysed; out of scope for this task.

## Not measured
- Natural-key basis on the live path (no identity-remap record is produced, hence the refusals).
- Other source projects.

## Cleanup
Run ended with restore_final: restore_evidence_final shows Target restored from the pinned baseline (sha256 41bc18b3...). FieldWorks not running. No git commits made.
