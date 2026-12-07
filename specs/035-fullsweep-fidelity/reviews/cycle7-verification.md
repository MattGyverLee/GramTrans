# Cycle 7 -- lex-verification (2026-12-07)

*Saved verbatim by the main session from lex-verification's returned report (the agent cannot write files).*

Summary: (A) Unit suite on 07f5fbc is clean: 6153 passed, 0 failed, 80 skipped, 13 xfailed. (B) T045d is NOT LANDED. (C) The owned-class walk finds 39 out-of-scope classes owned by in-scope ones, and every hand-list item is among them. The walk also finds 26 classes the hand list lacks.

flexicon.__file__ = D:\Github\_Projects\_LEX\flexicon\flexicon\__init__.py (not site-packages). Worktree at 07f5fbc. All project reads were read-only through open_project_readonly. Nothing was written, and Esperanto and Target were not opened.

## (A) Baseline
`python -m pytest tests/unit -q -p no:cacheprovider` ran in 129.65s and gave 6153 passed, 80 skipped, 13 xfailed, 0 failed. There are no failing node ids. The four capability-fingerprint failures from 2026-09-19 are gone, consistent with the re-pin in 2ef5a884. The passed count rose from 4926 to 6153.

## (B) T045d re-scope: NOT LANDED
- No module implements the unceilinged reader.
  - debug/fullsweep/field_reader.py does not exist.
  - The only code that enumerates the metadata is debug/fullsweep/field_dispatch.py:378-420. It is the pre-rescope design. It keeps `_STRUCTURAL_FLID_CEILING = 200` (line 380) and skips with `if fi < _STRUCTURAL_FLID_CEILING or mdc.get_IsVirtual(fi)` at line 420. It collects field names only and does no typed hvo+flid reads.
  - debug/probe_field_census_api.py and tests/verification/fidelity_census.py only mention GetFields and get_IsVirtual.
- census.py still uses the old model. syncable_fields and engine_omitted are still in the docstring at lines 18-34. class_field_coverage is at line 227 and omitted_growth at line 385.
- StTxtPara.ParseIsCurrent is not on the roster. A grep of all .json and .py files finds zero hits, and contracts/expected-divergent.json has zero occurrences.
- census.py has no per-field lost / ledger-covered block. A grep for `lost` and `ledger` returns nothing.
- No later commit implements it.
  - `git log --all --since=2026-09-24` over census.py, field_reader.py and expected-divergent.json shows only commits unrelated to T045d: f13ae8d7, 961078a4, 0c670a96, 5d0f886b, 70bc9972.
  - `git log --all -S"field_reader"` returns only 866f4a90 ("spec 35", 2026-09-24), the spec text itself.
  - The only 035 remote branch is origin/035-fullsweep-fidelity.

## (C) Owned-class walk
Method:
- IFwMetaDataCacheManaged(cache.MetaDataCacheAccessor) with GetFields(clid, True, All).
- Skipped get_IsVirtual fields; kept field types 23, 25, 27 (owning atomic, collection, sequence).
- Resolved each destination class with GetDstClsId and expanded it to all subclasses by walking GetBaseClsId.
- Instance counts from ObjectRepository.AllInstances() grouped by ClassName.
- The metadata has 193 classes.

CmObject-typed fields (ignored): only StTxtPara.AnalyzedTextObjects.

Owner abbreviations:
- "Poss" = the same eight owners each time: CmAnthroItem, CmPossibility, CmSemanticDomain, LexEntryInflType, LexEntryType, LexRefType, MoMorphType and PartOfSpeech, via .SubPossibilities.
- "StText" = 15 in-scope owners' StText-typed fields: CmAgent.Notes, CmAnthroItem/CmPossibility/CmSemanticDomain/LexEntryInflType/LexEntryType/LexRefType/MoMorphType/PartOfSpeech .Discussion, LexAppendix.Contents, Ph*Context.Description, Text.Contents.
- "Fs" = FsClosedFeature.Default, FsComplexFeature.Default, FsFeatStruc.FeatureSpecs.

| Out-of-scope class | In-scope owner.field | Abstract? | Ejagham Mini | Mbugwe |
|---|---|---|---|---|
| PhCode | PhPhoneme.Codes, PhBdryMarker.Codes | no | 34 | 83 |
| CmTranslation | LexExampleSentence.Translations, StTxtPara.Translations | no | 72 | 0 |
| CmDomainQ | CmSemanticDomain.Questions | no | 7938 | 7938 |
| CmAgentEvaluation | CmAgent.Approves, .Disapproves | no | 8 | 8 |
| CmAnnotationDefn | Poss | no | 15 | 15 |
| CmPerson | Poss | no | 1 | 6 |
| CmPossibilityList | ReversalIndex.PartsOfSpeech | no | 35 | 36 |
| ChkTerm, CmCustomItem, CmLocation | Poss | no | 0 | 0 |
| PhPhonRuleFeat | Poss | no | 0 | 8 |
| CmMedia | LexPronunciation.MediaFiles | no | 0 | 0 |
| CmMediaContainer | Text.MediaFiles | no | 0 | 0 |
| FsComplexValue | Fs | no | 0 | 433 |
| FsNegatedValue, FsOpenValue, FsDisjunctiveValue, FsSharedValue | Fs | no | 0 | 0 |
| FsFeatureSpecification | Fs | yes | 0 | 0 |
| FsFeatStrucDisj | FsFeatStruc.FeatureDisjunctions | no | 0 | 0 |
| PhIterationContext | PhSegRuleRHS.LeftContext/.RightContext | no | 0 | 14 |
| PhPhonContext, PhSimpleContext | PhSegRuleRHS.LeftContext/.RightContext/.StrucChange; PhMetathesisRule/PhRegularRule/PhSegmentRule.StrucDesc | yes | 0 | 0 |
| MoAffixProcess | LexEntry.AlternateForms/.LexemeForm, MoEndoCompound.Linker, MoExoCompound.Linker | no | 0 | 74 |
| MoAffixForm, MoForm | same LexEntry and Linker fields | yes | 0 | 0 |
| MoDerivStepMsa | LexEntry.MorphoSyntaxAnalyses | no | 0 | 0 |
| MoMorphSynAnalysis | LexEntry.MorphoSyntaxAnalyses | yes | 0 | 0 |
| MoReferralRule | MoInflClass.RulesOfReferral, PartOfSpeech.RulesOfReferral | no | 0 | 0 |
| MoDeriv | WfiAnalysis.Derivation | no | 0 | 0 |
| MoAdhocProhib | MoAdhocProhibGr.Members | yes | 0 | 0 |
| Note | Segment.Notes | no | 0 | 0 |
| Publication | ReversalIndex.Publications, Text.Publications | no | 0 | 0 |
| PubHFSet | ReversalIndex.HeaderFooterSets, Text.HeaderFooterSets | no | 0 | 0 |
| StFootnote, StJournalText, ScrFootnote | StText | no | 0 | 0 |
| ScrTxtPara | StText.Paragraphs | no | 0 | 0 |
| StPara | StText.Paragraphs | yes | 0 | 0 |

Cross-check against cycle6-domain.md lines 143-160:
- Hand list vs walk: all 14 hand-list items are found by the walk. The Fs value classes are all present.
- Walk beyond hand list, concrete: CmAnnotationDefn, CmPerson, CmPossibilityList, CmMediaContainer, ChkTerm, CmCustomItem, CmLocation, PhPhonRuleFeat, MoDeriv, Publication, PubHFSet, StFootnote, StJournalText, ScrFootnote, ScrTxtPara. The two with real instances are CmAnnotationDefn (15 in both projects) and CmPossibilityList (35 or 36).
- Walk beyond hand list, abstract (8, no instances): FsFeatureSpecification, PhPhonContext, PhSimpleContext, MoAffixForm, MoForm, MoMorphSynAnalysis, MoAdhocProhib, StPara.
- Hand list beyond walk: none.
- Largest gaps by instance count:
  - Ejagham Mini: CmDomainQ 7938, CmTranslation 72, PhCode 34, CmPossibilityList 35.
  - Mbugwe: CmDomainQ 7938, FsComplexValue 433, PhCode 83, MoAffixProcess 74.
  - Mbugwe also has PhIterationContext 14 and PhPhonRuleFeat 8.

Caveats:
- The walk is one level deep. It covers only owners that are in in_scope_classes. An out-of-scope class that owns further classes is not expanded (e.g. CmPossibilityList owning CmPossibility; MoAffixProcess owning its input and output parts). A transitive closure is a follow-up for T045h.
- MoForm and MoMorphSynAnalysis are already in excluded_not_measurable as abstract.
- The identical Ejagham and Mbugwe counts for CmDomainQ, CmAgentEvaluation and CmAnnotationDefn come from the shipped default lists.
- Scratch outputs (session-local, not tracked): walk.py, walk_ej.txt, walk_mb.txt, unit.txt in the session scratchpad.
