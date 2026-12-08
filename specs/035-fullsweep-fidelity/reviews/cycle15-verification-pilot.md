*Saved verbatim by the main session from lex-verification's returned report.*

# Cycle 15 live verification pilot (T045i)

**Projects opened:** Ejagham Mini (read-only), Target (restored, written via transfer, then read-only). No other project.
**Pre-flight:** no FieldWorks.exe running. The other python.exe processes were pyright and three mock-marked pytest runs (`not requires_live_project`, `not requires_flex`), so none were live LCM.
**Imports:** flexicon is `D:\Github\_Projects\_LEX\flexicon\flexicon\__init__.py`. `debug.fullsweep` comes from the branch worktree.
**Branch SHA actually imported: 6f11f93**, not 6e91bcc. The parallel commit changes only `expected-divergent.json` (1 line, a roster FR label) and two test files. `git diff main..HEAD -- src` is empty, so gramtrans is identical either way. The transfer step (step 2) imported gramtrans from main's `src`. The measurement step (step 3) imported it from the branch worktree's `src`.
**Scratch scripts:** `c15_xfer.py` and `c15_meas3.py` in the scratchpad.

## Steps 1-2: restore and transfer
- Restore of Target from `backups/Target 2026-07-06 0218.fwbackup` succeeded (11 files).
- `run_full_transfer(..., exclude=frozenset(), ws_mapping_mode="full")` returned without raising (rc 0). There is no rc field in the report. The report records 13.0 s; the whole process took 116.5 s.
- Categories with added>0:

| Category | Added |
|---|---|
| GRAM_CATEGORIES | 15 |
| INFLECTION_FEATURES | 5 |
| CUSTOM_FIELDS | 2 |
| FEATURE_STRUCT_TYPES | 3 |
| VARIANT_TYPES | 5 |
| AFFIXES | 88 |
| SLOTS | 9 |
| AFFIX_TEMPLATES | 7 |
| STEMS | 164 |
| PH_ENVIRONMENT | 4 |
| PHONEMES | 11 |
| NATURAL_CLASSES | 3 |
| TEXTS | 9 |

- SEMANTIC_DOMAINS added 0 and skipped 1792.
- `deferred_link_failures` has **1 entry**, so there are no further samples. It is `complex_feature_type_ra`, owner a45b03d4..., message "WRITE_FAILED: TypeRA -> 135f8aa2...: TypeRA assignment returned normally but read-back does not confirm type_guid=135f8aa2...".

## Step 3: production path
- `debug.run_fullcopy_sweep.build_field_plane` was driven headlessly with its own `classes=in_scope` (80 in-scope classes) and no CmCell exclusion. It completed with `measured: True` in 39.8 s and no `ClassCategoryMapError`.
- Driver caveat: pairing is GUID-equal `payload_equal` calls on the production comparator. It does not go through `reconcile_objects`, because there is no pre-transfer census.

| Side | Classes compared | Objects read / enumerated | Field reads | Unreadable |
|---|---|---|---|---|
| Source | 46 | 14925 / 15142 | 197261 | 0 |
| Target | 44 | 12929 / 13136 | 167575 | 0 |

- 41 classes were compared in pairs, all in-scope (subset check True), with 4734 pairs.
- 10191 source objects have no GUID-match in Target: CmDomainQ 7938, CmAnthroItem 859, PunctuationForm 586, WfiMorphBundle 219, WfiAnalysis 136, WfiGloss 135, ReversalIndexEntry 135, CmTranslation 72.
- **OUT classes, listed and not compared (34):** ChkTerm, CmAgentEvaluation, CmAnnotationDefn, CmCustomItem, CmLocation, CmMedia, CmMediaContainer, CmPossibilityList, the Fs* family (7), MoAdhocProhib, MoAffixForm, MoDeriv, MoDerivStepMsa, MoInsertNC, MoModifyFromInput, MoReferralRule, MoRuleMapping, Note, PhContextOrVar, PhPhonContext, PhSimpleContext, PubHFSet, Publication, ScrFootnote, ScrTxtPara, StFootnote, StJournalText, StPara.
- CmCell is present but not in scope, so it was neither read nor compared.
- Comparisons: 64937 performed, 11201 refused. 11198 refusals are FR-078 (integer fields not declared numeric); 3 are FR-085 (natural-key roster).
- **7785 findings**, all DISTORTED:
  - ws-alternatives, unmapped-writing-system-with-no-skip-record: 4595
  - order, content-mismatch: 2168
  - link, SILENTLY_UNSET: 831
  - ws-alternatives, content-mismatch: 102
  - shape, absent-from-target: 43
  - structure, content-mismatch: 42
  - text, content-mismatch: 3
  - ws-alternatives, leading-or-trailing-whitespace: 1
- **OwnerPlacement residue: 42**, all structure/content-mismatch. The count is by owned class, and the owner is a singleton whose GUID differs between source and Target.
  - PartOfSpeech 18, owner field Possibilities.
  - ReversalIndexEntry 10, owner field Subentries.
  - CmSemanticDomain 9, owner field Possibilities.
  - CmAgent 4, owner field AnalyzingAgents (source owner 0009781f..., target owner e5e9c8ee...).
  - CmFolder 1, owner field FilePathsInTsStrings.
- Three samples are CmAgent 1257a971..., 5093d7d7... and 67e9b8bf.... Each has source owner 0009781f... versus target owner e5e9c8ee... on AnalyzingAgents.
- **SILENTLY_UNSET (831), top by class.field:** WfiMorphBundle.Morph 275, WfiMorphBundle.Sense 275, WfiMorphBundle.Msa 273, CmAgent.Notes 4, WfiMorphBundle.InflType 4. There are only 5 distinct class.field entries.
- **Order content-mismatch, top by class.field:**

| class.field | Count |
|---|---|
| CmSemanticDomain.Questions | 1785 |
| WfiAnalysis.Evaluations | 142 |
| Segment.Analyses | 100 |
| LexExampleSentence.Translations | 72 |
| WfiWordform.Analyses | 61 |
| PhNCSegments.Segments | 3 |
| PhBdryMarker.Codes | 2 |
| CmPossibility.SubPossibilities | 1 |
| LexEntryInflType.SubPossibilities | 1 |
| WfiAnalysis.Meanings | 1 |

- No order finding is a target-superset (additive target items). Source items are missing from Target.
  - Target is a strict subset (loss) for WfiAnalysis.Evaluations 142, WfiWordform.Analyses 61, Segment.Analyses 24, CmPossibility.SubPossibilities 1 and WfiAnalysis.Meanings 1.
  - Both sides have items the other lacks ("both-differ"): CmSemanticDomain.Questions 1785, Segment.Analyses 76, LexExampleSentence.Translations 72, PhNCSegments.Segments 3, PhBdryMarker.Codes 2.
  - One pure reorder: LexEntryInflType.SubPossibilities.
- Other findings: 27 shape findings on LexSense.Target Equivalent; 78 ws-alternatives content-mismatch on StTxtPara.Contents.

## Step 4: CmCell
A child process, `classes=None` gather of Ejagham Mini (read-only), completed: 65 classes enumerated, 65 measured, 0 unreadable, 15142 objects read, CmCell present, 19.1 s. The crash is fixed.

## Step 5: unmapped-ws split (read-only)
- **Union-tags mapping.** `handle_to_tag` and `ws_keys` hold only the active tags (en, etu), so a mapping built from them alone changes nothing. I therefore scanned the values actually read.
  - Source: en, fr, es, zh-CN, etu, etu-x-Eastern, etu-fonipa.
  - Target: en and etu only.
- **Re-compare.** I rebuilt the "full" mapping from the union of both sides and re-compared with the same in-scope sides and the same ws mode; refusals are identical. The 4595 unmapped findings all became "lost" (absent-from-target). Total findings stay at 7785.
- **Split (alternatives):**

| Tag | Match | Absent-from-target | Content-mismatch |
|---|---|---|---|
| fr | 0 | 4368 | 0 |
| es | 0 | 3789 | 0 |
| zh-CN | 0 | 2183 | 0 |
| etu-fonipa | 0 | 122 | 0 |
| etu-x-Eastern | 0 | 96 | 0 |

- **Per top class.field (all absent-from-target):** CmSemanticDomain.Name 4981, CmSemanticDomain.Description 4303, CmSemanticDomain.Abbreviation 680, LexPronunciation.Form 122, MoMorphType.Name 53, MoMorphType.Abbreviation 38, MoStemAllomorph.Form 38, LexEntry.CitationForm 34, MoMorphType.Description 34, LexEntryType.Name 28.
- **Target store, read-only open:**
  - fr, es, zh-CN, etu-fonipa and etu-x-Eastern: `ExistsInStore` False, `Exists` False.
  - en and etu: both True.
- **Reading:** the "unmapped" findings are real loss of non-active-WS alternatives. The tags are not in Target's store and none were transferred.

Target was left as transferred.

## Defect list
1. The 42 OwnerPlacement findings are singleton-owner GUID differences (LangProject, LexDb and similar), not data loss. They are a comparator residue; T035 is flagged.
2. 831 SILENTLY_UNSET links plus order loss on WfiAnalysis, WfiMorphBundle, WfiGloss, Segment and CmDomainQ reflect Wordforms and Texts content that was not transferred or not matched. The scope is outside T045i; the pilot only measures it.
3. Non-active-WS alternatives (fr, es, zh-CN, etu-fonipa, etu-x-Eastern) are absent from Target, which has no store entry for them.
4. 11198 FR-078 refusals leave integer fields uncompared.
5. One deferred-link failure: `complex_feature_type_ra`, TypeRA read-back not confirmed.
6. The harness records no explicit rc.

PILOT: PASS. The fix targets (production in-scope path, CmCell crash, no ClassCategoryMapError) are verified live. The findings are measured transfer gaps, not harness defects.
