# Issue #138 — lex-lead cycle 1 (Preview COMPLETE source order)

## Diagnosis

Open P0/P1 without an open PR: none actionable (#22 is feature-scale; #305 is ready-for-human). Selected **#138** (P3 umbrella, no open PR for this slice) — cycle-1 QC P2 from `cycle1-lex-qc-108.md`: Preview `render_struct_type_features_rs` used classifier `desired` on COMPLETE rows, which is the **target** sequence (`tuple(current)`). When target-only members sit between source members, that sequence is not the source order linguists use to compare Preview to Move. Cycle 2 stopped printing a misleading tail entirely; the issue still asked to verify and to show **source** order when the row names a sequence.

## Resolution

- On `FEATURES_RS_COMPLETE`, append ` -> [<resolvable members in source order>] (source order)` derived from `ref["members"]` minus unresolved GUIDs — same shape as Wire-at-create, never the target-only-interleaved sequence.

## Verification

- `tests/unit/test_issue108_features_rs_repair.py::TestPreviewMove::test_preview_repair_rows_equal_move_writes`
- Full `tests/unit/test_issue108_features_rs_repair.py`

**Verdict: GO** — refs #138 (COMPLETE Preview source-order narration).