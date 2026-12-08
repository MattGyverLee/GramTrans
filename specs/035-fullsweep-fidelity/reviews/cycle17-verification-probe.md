*Saved verbatim by the main session from lex-verification's returned report.*

# Cycle 17 -- lex-verification live probe: MoAffixProcess re-measure and drop-name join

Ejagham Mini holds 0 MoAffixProcess, so the R2 premise ("13 -> 0 Ejagham") does not hold for this project. The drop-name join premise also fails: engine drops use property-style names (`MorphRA`) while the reader uses mdc names (`Morph`), so a naive exact join fails.

**Projects opened:** Ejagham Mini (read-only), Target (restored, written by the transfer, then read-only). No other project.

**Pre-flight:** no FieldWorks.exe running. 13 python.exe processes were present (pyright and other sessions' runs). I did not touch them.

**Imports:**
- flexicon: `D:\Github\_Projects\_LEX\flexicon\flexicon\__init__.py` (not site-packages).
- gramtrans: `D:\Github\_Projects\_LEX\GramTrans\src\gramtrans\__init__.py`.
- Main checkout SHA **7eff3bc**. `debug.fullsweep` was imported from main. No repo files were modified.

**Restore and transfer:**
- Restore from `Target 2026-07-06 0218.fwbackup` succeeded.
- `run_full_transfer("Ejagham Mini", "Target", ..., exclude=frozenset(), ws_mapping_mode="full")` completed in 78 s without raising.
- Categories with added>0 match the cycle-15 pilot: AFFIXES 88, STEMS 164, GRAM_CATEGORIES 15, TEXTS 9, SLOTS 9, AFFIX_TEMPLATES 7, and so on.
- `report.dropped_items` held **1751** records (the raw `artifact.drops` shape).
- The drops were captured to the scratchpad file `C:\Users\thoua\AppData\Local\Temp\claude\d--Github--Projects--LEX-GramTrans\9df4a92b-f0dd-4098-b8ad-da99f1e6fe25\scratchpad\drops.json`.

**(a) MoAffixProcess re-measure** (census of all objects in each project via `ICmObjectRepository.AllInstances`, matched on `ClassName`)

| Class | Source (Mini) | Target after transfer | GUID overlap |
|---|---|---|---|
| MoAffixProcess | 0 | 0 | 0 |
| MoCopyFromInput | 0 | 0 | 0 |
| MoInsertPhones | 0 | 0 | 0 |
| PhVariable | 0 | 0 | 0 |
| MoInsertNC | 0 | 0 | 0 |
| MoModifyFromInput | 0 | 0 | 0 |
| MoDeriv | 0 | 0 | 0 |
| MoAffixForm | 0 | 0 | 0 |

- **Source check:** the census is not blind. Mini has 15142 objects in total, including MoAffixAllomorph 106 and MoStemAllomorph 187.
- **R2 premise:** Mini has **0**, not 13. The 13 must have come from a different Ejagham project, which I did not open. Ngoreme was not opened either.
- **Drop records:** none have an owner or item that is an affix-process class. The only Mo*/Ph* owner kind in the drops is `MoForm` (293), and those are MorphTypeRA drops on MoAffixAllomorph.
- **Verdict: not measurable on Mini (0 -> 0).** Whether the `_reproduce_affix_process` create path in `categories.py` fixes the loss needs a source that actually holds MoAffixProcess.

**(b) Drop-name join**

Distinct drop `field_name` forms, with `owner_kind` and one sample (`owner_guid` prefix, reason):

| field_name | owner_kind | count | sample owner / reason |
|---|---|---|---|
| CategoryRA | WfiAnalysis | 355 | 58269cf2 / source writing system '999000006' absent in target |
| MorphTypeRA | MoForm | 293 | 9c42de76 / shared-default diverged |
| MorphRA | WfiMorphBundle | 283 | aafd2abd / referent not copied to target |
| SenseRA | WfiMorphBundle | 283 | aafd2abd / referent not copied to target |
| MsaRA | WfiMorphBundle | 280 | aafd2abd / referent not copied to target |
| verdict | WfiAnalysis | 146 | 58269cf2 / approve downgraded to needs-review: unresolved morph-bundle reference(s) |
| AnalysesRS | Segment | 103 | 9e98fadd / alignment token had no copied target referent |
| InflTypeRA | WfiMorphBundle | 4 | 6bff0b33 / referent not copied to target |
| VariantEntryTypesRS | LexEntryRef | 2 | ff3f5856 / shared-default diverged |
| TypeRA | FsComplexFeature | 1 | a45b03d4 / WRITE_FAILED ... read-back does not confirm type_guid |
| Form | WfiGloss | 1 | 5607eb34 / gloss form has no mappable writing system |

All 1751 `owner_guid` values resolve to objects in the source. The join table below uses 20 samples (2 per distinct form), fewer than the 25 allowed.

| Drop field_name | Reader GetFieldName | Owner class (actual) | Match |
|---|---|---|---|
| MorphTypeRA | MorphType | MoAffixAllomorph | suffix-strip |
| VariantEntryTypesRS | VariantEntryTypes | LexEntryRef | suffix-strip |
| TypeRA | Type | FsComplexFeature | suffix-strip |
| CategoryRA | Category | WfiAnalysis | suffix-strip |
| AnalysesRS | Analyses | Segment | suffix-strip |
| MorphRA | Morph | WfiMorphBundle | suffix-strip |
| MsaRA | Msa | WfiMorphBundle | suffix-strip |
| SenseRA | Sense | WfiMorphBundle | suffix-strip |
| InflTypeRA | InflType | WfiMorphBundle | suffix-strip |
| Form | Form | WfiGloss | exact |
| verdict | none | WfiAnalysis | none |

- **Suffix-strip:** the tested suffixes were RA/RS/OA/OS/RC/OC, and in the 20 samples only RA and RS occurred. Eight drop forms (about 1605 of the 1751 drops) join only after stripping the two-letter suffix.
- **No match:** `verdict` (146 drops) is a synthetic field with no LCM counterpart. A join on field name will never match it.
- **owner_kind versus actual class:** the drop's `owner_kind` can differ from the LCM class of the `owner_guid` object. For example `MoForm` is the kind for an object whose actual class is MoAffixAllomorph. A join must resolve the class from the GUID, not trust `owner_kind`.
- **Drops with no `item_guid`:** 1 (skipped by `drop_records_from_artifact`). This is the WfiGloss `Form` drop, whose `owner_guid` is present. Drops with no `owner_guid`: 0.
- **`#\d+` in any drop reason:** 0 hits, so EBS-001 is not triggered by this run.

**Anomalies:**
- **Typed-field drop:** `FsComplexFeature.TypeRA` is a WRITE_FAILED (read-back unconfirmed). It matches the pilot's single deferred-link failure.
- **Repeated drops:** `shared-default diverged` accounts for 295 drops (MoForm.MorphTypeRA and LexEntryRef.VariantEntryTypesRS).

**Scratch scripts, in the scratchpad directory:** `c17_xfer.py`, `c17_meas.py`, `s.py`, `xfer.log`.

Target was left in the transferred state.
