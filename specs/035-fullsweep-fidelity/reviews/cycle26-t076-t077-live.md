# Cycle 26: T076 + T077, implementation and the live run (Ejagham Mini -> Target)

Branch 035-t076-t077-prereqs. Code: 6514495 (T076), 795775c (T077). Not merged.

## The live run
- One serialized CLI run, 2026-12-14, on HEAD 795775c:
  `python debug/run_fullcopy_sweep.py project --source "Ejagham Mini" --target Target --backup "backups/Target 2026-07-06 0218.fwbackup" --baseline-sha256 41bc18b3...0995 --intent baseline --exclude-categories "" --diagnostic-level normal`
- flexicon: C:\Github\flexicon, a clean tree at tag v4.13.0. Preflight ok, exit 0.
- Outcome: all 7 phases completed, `errors` [], and restore_final restored Target to the pinned sha256 41bc18b3.
  Verdict UNEXPLAINED_LOSS, exit 1, from 12,707 unresolved findings; cycle 25 had 12,842. This is the expected known-findings verdict, not a crash.
- Artifact: scratchpad/035_sweep/artifacts/Ejagham Mini.json (sha256 prefix eb79a10c7b1b9cd1). It is gitignored and ephemeral.

## Acceptance
| Criterion | Before | This run |
|---|---|---|
| T076: CATEGORY-COVERAGE never-attempted | 12 | **0** (guard PASS) |
| T076: covered-via-parent / declared no-object / source-empty corroborated | n/a | **4 / 4 / 4** |
| T077: RIE extras untraceable | 134 | **0** (144 new: 134 traced via identity-remap, 10 by GUID) |
| T077: accounting identity_substitution | 0 | **135** (ReversalIndex 1, ReversalIndexEntry 134) |
| T077: OwnerPlacement refused (RIE) | 10 | **0**; by_basis natural-key = 10 |
| T077: LexEntryInflType link refusals | 3 | **0** (link performed 3, findings 0) |

What the three T076 states hold:
- (a) allomorph, entry, msa, sense.
- (b) custom_fields, exception_features, pos_inflectable_feats, writing_systems_check. The guard message names what stays uncompared: custom-field definitions and writing-system configuration.
- (c) inflection_classes, phonological_rules, stem_names, strata, each marked `fidelity_demonstrated: false`.

## Residue (not T076/T077)
- NO-EXTRA still fails: 72 CmTranslation are untraceable. This is T075's drafted example-translation defect; its issue awaits the user's approval.
- Unaccounted, in the classes T077 touched:
  - ReversalIndexEntry 1: the top-level entry T075 found was never created.
  - LexEntryInflType 8 and ReversalIndex 1: identity- or remap-matched objects whose payload diverged (LexEntryInflType ws-alternatives 28 findings). These are field-level losses (#305 family), not identity defects.
- Remap coverage is ReversalIndex, ReversalIndexEntry and LexEntryInflType. The other roster classes (WfiWordform, PhPhoneme, PhNCSegments, PhNCFeatures, PartOfSpeech, MoMorphType) are NOT covered. The record declares `covered_classes`, so those classes keep the FR-085 refusal and are not read as mismatches. Follow-up: build their keys.

## Gate
- `pytest tests/unit -m "not integration and not requires_live_project"`, with the 3 wizard files that fail collection under full-suite ordering ignored: 5945 passed, 56 failed.
  - Parent 0f55cbe gives 56 failed / 5907 passed, so the 56 failures and the 3 collection errors are pre-existing, environment- and order-dependent UI tests. They pass in isolation, and src/ is untouched by this branch.
- `-k "035 or 038"`: 2717 passed, 0 failed. Negative controls were re-recorded twice (after T076 and after T077), all 19 ok.
