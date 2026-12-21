# Issue #138 — lex-lead cycle 1 (Preview COMPLETE source order)

## Issue selection (lex-lead)

- **Open P0/P1 without a dedicated open PR:** none on unfixed `main` (#22 epic; #305 ready-for-human; #318/#307 fixes await merge in #343).
- **Chosen:** **#138** (P3 umbrella) — cycle-1 QC P2 from `cycle1-lex-qc-108.md`: Preview `render_struct_type_features_rs` used classifier `desired` on COMPLETE rows, which is the **target** sequence (`tuple(current)`). When target-only members sit between source members, that sequence is not the source order linguists use to compare Preview to Move.

## Diagnosis

`FEATURES_RS_COMPLETE` rows used an empty tail after cycle 2 removed a misleading target sequence print, but linguists still need **source** member order on rows that name a sequence. Wire-at-create already prints `desired` (source-resolvable order); COMPLETE should mirror that shape without interleaved target-only GUIDs.

## Resolution

- On `FEATURES_RS_COMPLETE`, append ` -> [<resolvable members in source order>] (source order)` from `ref["members"]` minus unresolved GUIDs.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue108_features_rs_repair.py -q
```

**NOT live-verified** (host-free classifier/preview unit tests only).

**Verdict: GO** — refs #138 (COMPLETE Preview source-order narration).