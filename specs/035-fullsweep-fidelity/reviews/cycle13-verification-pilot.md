*Saved verbatim by the main session from lex-verification's returned report.*

# Cycle 13 -- lex-verification: live pilot pair (Mini -> Target)

Projects opened: only `Ejagham Mini` (read-only) and `Target` (restored, written, then read). No other project was opened.

## 1. Commands and environment
- flexicon resolved to `D:\Github\_Projects\_LEX\flexicon\flexicon\__init__.py`, not site-packages.
- **Restore:** `restore_target('Target', backup_path='backups/Target 2026-07-06 0218.fwbackup')` from `tests/integration/harness/restore.py`. It printed "[DONE] Restore of 'Target' completed (11 files)." restore.py has no CLI, so I called the function.
- **Transfer:** scratchpad `xfer.py` calls `harness.full_run.run_full_transfer("Ejagham Mini","Target",<Target path>, exclude=FULL_COVERAGE, ws_mapping_mode="full", report_path=...)`.
  - `FULL_COVERAGE` is `frozenset()`, so STEMS was not excluded.
  - It took 72.9 s and returned rc 0.
  - The transfer imported gramtrans from the MAIN checkout `src`.
- **Categories with added > 0:**
  - GRAM_CATEGORIES 15, INFLECTION_FEATURES 5, CUSTOM_FIELDS 2, FEATURE_STRUCT_TYPES 3, VARIANT_TYPES 5
  - AFFIXES 88, SLOTS 9, AFFIX_TEMPLATES 7, STEMS 164
  - PH_ENVIRONMENT 4, PHONEMES 11, NATURAL_CLASSES 3, TEXTS 9
  - The run report also has a non-empty `deferred_link_failures` key; I did not inspect it.
- **Read and compare:** scratchpad `cmp.py`, run with `python -u`.
  - Imports came from the branch worktree (`GramTrans-035-engine-gap-ledger`, 361b8bb): `debug.fullsweep.fieldplane`, `field_reader`, `census`, and `src\gramtrans` (flexinit).
  - It uses `gather_field_plane_side` on both sides and a `FieldPlaneComparator`.
  - The ws mapping is `build_ws_mapping_for_mode("full")`.
  - I paired objects by identical GUID and called `payload_equal(cls, g, g)`.
  - Scripts and logs are in `C:\Users\thoua\AppData\Local\Temp\claude\d--Github--Projects--LEX-GramTrans\9df4a92b-f0dd-4098-b8ad-da99f1e6fe25\scratchpad\` (`xfer.py`, `cmp.py`, `cmp.log`, `cmp2.log`, `report.json`).

## 2. Results

**(a) Pilot (GUID-matched LexSense, 250 pairs; Mini has 250 senses, Target has 250).**
- `Gloss`: 250 compared, 242 match, 8 findings.
  - All 8 are `ws-alternatives / unmapped-writing-system-with-no-skip-record`: Mini's `fr` alternative ("deux", "un/une") is absent in Target.
  - The `en` alternative matches in all 250.
- **`Target Equivalent`: 250 compared, 27 LOST** (shape / absent-from-target, DISTORTED). Mini has 27 non-empty values (not the 23 in the brief) and Target has 0. Its custom-field definition did transfer (CUSTOM_FIELDS added 2) but its values did not.
- Senses transferred, so the MoForm fallback was not needed. For reference, `MoStemAllomorph."Allomorph Comment"` has 7 findings in 187 compared, and `MoAffixAllomorph` has 2 in 106.
- **The comparator received a typed `field_type` for every compared field:** 78,769 typed calls, 0 untyped (legacy shape inference). I counted these by wrapping `compare_field`.
- **Pilot is a PASS, with one caveat.** Gloss is not literally clean because 8 of 250 differ. The cause is writing-system scope, not Gloss handling.

**(b) Target read** (Target holds 13,136 objects after the transfer).

| Measure | Target | Mini (for reference) |
|---|---|---|
| Objects enumerated | 13,136 | 15,142 |
| Classes with objects | 61 | 65 |
| Classes measured | 60 | 64 |
| Objects read | 13,107 | 15,113 |
| Stored-field reads | 170,788 | 200,621 |
| Unreadable classes | 0 | 0 |
| Gather time | 9.6 s | 15.1 s |

- Total compare wall time was about 32 s; in the first full run only the three CmCell-excluded gathers differed from this.
- CmCell is excluded on both sides (see 3d). The 29 excluded objects are the difference between enumerated and read.

**(c) Findings.**
- Pairs matched: 4,908 across 56 classes.
- Mini objects with no GUID match in Target, which are not counted as findings:
  - CmAnthroItem 859, CmDomainQ 7,938, CmTranslation 72, PunctuationForm 586
  - ReversalIndexEntry 135, WfiAnalysis 136, WfiGloss 135, WfiMorphBundle 219, WfiWordform 49
  - PhPhoneme 21, PhCode 23, and others
- Comparisons: 66,745 performed, 12,024 refused. 12,021 of the refusals are "integer field not declared numeric (FR-078)". 3 are FR-085 natural-key links.
- **7,927 findings, by kind and subtype:**

| Kind | Subtype | Count |
|---|---|---|
| ws-alternatives | unmapped-writing-system-with-no-skip-record | 4,625 |
| order | content-mismatch | 2,174 |
| link | SILENTLY_UNSET | 832 |
| structure | content-mismatch | 145 |
| ws-alternatives | content-mismatch | 102 |
| shape | absent-from-target | 43 |
| text | content-mismatch | 4 |
| scalar | content-mismatch | 1 |
| ws-alternatives | leading-or-trailing-whitespace | 1 |

- **OwnerPlacement (FR-060): 145 findings, all `structure/content-mismatch`.** In every one the owner GUID differs.
  - By source owner class: LangProject 108, CmPossibilityList 27, ReversalIndexEntry 10.
  - The singleton-owner cases are the 108 under LangProject. Examples: StStyle 54 and CmFilter 26. Each carries a per-project LangProject GUID.
  - Sample: `CmAgent 1257a971...` has source owner `0009781f...` and target owner `e5e9c8ee...`, both with field `AnalyzingAgents`.
  - Other classes in the 145: PartOfSpeech 18, CmSemanticDomain 9, CmAgent 4, and singletons such as LexDb, MoMorphData, PhPhonData and RnResearchNbk with 1 each.
- **Unmapped-ws (FR-070): 4,625 findings.** By alternative:

| Writing system | Count |
|---|---|
| fr | 4,397 |
| es | 3,815 |
| zh-CN | 2,205 |
| etu-fonipa | 122 |
| etu-x-Eastern | 96 |

  - Cause: both sides' `WritingSystems.GetAll()` return only `en` and `etu`, so the "full" mapping declared only those two. Other alternatives are unmapped.
  - Sample (etu-x-Eastern): `LexEntry 0552dafb... CitationForm` has source `{etu:"ndi\u0301k", etu-x-Eastern:"nde\u0301k"}` and target `{etu:"ndi\u0301k"}`.
- **Other samples, 3 each (full JSON in `cmp.log`; the source/target values were not captured in my notes):**
  - **link:** the first three are all `CmAgent.Notes` SILENTLY_UNSET. The largest group is WfiMorphBundle Morph/Sense/Msa at about 275 each.
  - **structure:** the first three samples are all the `CmAgent` OwnerPlacement rows already cited above.
  - **ws-alternatives:** the three samples are `CmPossibility.Name` and `Abbreviation` rows.
  - **order:** the first three samples are `CmPossibility.SubPossibilities` and `CmPossibilityList.Possibilities` rows.
  - **shape:** the first three are the `FsClosedFeature` and `FsComplexFeature` `CatalogSourceId` rows (for example fNum, fBantuClass, cNounAgr).
  - **text:** `MoMorphType.Postfix` and `Prefix` have `^` against `~`; `MoStemAllomorph.LiftResidue` has `<lift-residue></lift-residue>` against `GT|GT-...|Ejagham Mini|...`.
  - **scalar:** `StStyle.IsModified` is true in source and false in target (1 finding).

**(d) Exceptions and unclassified findings.**
- **Hard process crash, CmCell.**
  - The reader crashed the whole process, not a catchable exception.
  - Verbatim: `Unhandled Exception: System.NullReferenceException: Object reference not set to an instance of an object. at Python.Runtime.MethodBinder.Invoke(...)`.
  - It happens in `FieldReader._read` for `CmCell.Contents` (a String read via `sda.get_StringProp`) on Mini object `cc15dfa6-a574-4099-8ed4-4adca765677f`.
  - A prior `FLExInitialize` access-violation trace appeared but was benign.
  - Workaround: CmCell is excluded from both gathers via `classes=`. This is a reader defect to fix on the branch.
- **ClassCategoryMapError (FR-136), verbatim:** `'CmFilter' has no row in class-category-map.json, so this map has no statement about which category creates it...`.
  - It aborted the first compare attempt.
  - Eleven classes have no row: CmFilter, CmOverlay, CmPossibilityList, DsDiscourseData, FsFeatureSystem, LexDb, MoMorphData, PhPhonData, PhPhonemeSet, RnResearchNbk, StStyle.
  - I worked around it with a try/except wrapper that returns no category.
- **UNCLASSIFIED findings: 0.**

## 3. Target state
Target was left as transferred. I did not restore it again. Both read passes were read-only.

PILOT: PASS (matched LexSense pairs show Gloss `en` matching, and `Target Equivalent` is reported LOST in 27 of 250 via the typed path; two reader/contract defects found, CmCell hard crash and 11 unmapped classes in class-category-map).
