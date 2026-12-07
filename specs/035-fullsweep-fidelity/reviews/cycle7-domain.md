# Cycle 7 -- lex-domain rulings R1-R7 (2026-12-07)

*Saved verbatim by the main session from lex-domain's returned report (the agent cannot write files).*

SUMMARY: Rule IN for classes with real authored instances in the calibration corpora (PhCode, CmTranslation, MoAffixProcess, FsComplexValue, PhIterationContext, PhPhonRuleFeat, CmPerson). Rule OUT for shipped reference data, abstract classes, and zero-instance classes, but every OUT is "unmeasured", never "clean", and lapses if a corpus shows instances.
Build T045h+T069 as one change, and T045g may precede T045d only with explicit "not measured" markers.

R1. Verdicts (OUT reasons are verbatim-ready; zero-instance means 0 in both Ejagham Mini and Mbugwe):
- IN: PhCode (phoneme graphemes, user-authored orthography; 34/83). CmTranslation (example and free translations; 72/0). MoAffixProcess (74 Mbugwe affix-process allomorphs; see R2). FsComplexValue (433 Mbugwe; grammatical feature values the inflection and natural-class features depend on). PhIterationContext (14; rule-environment content). PhPhonRuleFeat (8; rule feature content). CmPerson (1/6; user-authored informant/person entries).
- OUT CmDomainQ: "Standard SIL semantic-domain questions, shipped identically (7,938) with every project and carried with their stock-GUID CmSemanticDomain owner; not authored grammar content."
  - Excluding it hides no loss the count census would not catch, but only if the census compares per-class instance counts source vs target. Per tasks.md ~932, 7,938 is an in-scope-roster gap, not a measured target loss. T045h must confirm the count census flags a 7,938 -> 0 shortfall, or else move CmDomainQ IN. A per-field edit to a question string would go unseen.
- OUT CmAgentEvaluation (8/8) and CmAnnotationDefn (15/15): "Shipped default parser-agent and annotation-definition records, identical across projects; not grammar content."
- OUT CmPossibilityList (35/36): "Container for the reversal-index parts-of-speech list; unreachable until ReversalIndex itself is dispatchable (T070); revisit with it." Its transitive closure (CmPossibility children) is unwalked, so this is unmeasured.
- OUT, zero instances (reason: "Absent from every calibration corpus; authored only via rarely used FLEx features"): FsNegatedValue, FsOpenValue, FsDisjunctiveValue, FsSharedValue, FsFeatStrucDisj, MoDerivStepMsa, MoReferralRule, MoDeriv, Note, CmMedia, CmMediaContainer, ChkTerm, CmCustomItem, CmLocation.
- OUT, non-grammar zero-instance: Publication and PubHFSet ("print-layout configuration, not language description"). StFootnote, StJournalText, ScrFootnote and ScrTxtPara ("Scripture/Paratext content, outside lexicon and grammar scope").
- OUT, abstract (8 classes, none instantiable): FsFeatureSpecification, PhPhonContext, PhSimpleContext, MoAffixForm, MoForm, MoMorphSynAnalysis, MoAdhocProhib, StPara. Reason: "Abstract; no instances can exist."
- Required marker on every OUT: if any run's source holds instances (>0), the artifact reports "present-unmeasured", not clean. This matters for Note, the Fs variants and MoDerivStepMsa in other corpora.

R2. T069 wins: MoAffixProcess goes IN. It is a real, populated grammar class (74 Mbugwe) and a measured engine gap (13->0 Ejagham, 1->0 Ngoreme). It already sits in CENSUS_ADDITIONS, so putting it on an exclusion list would give it two census rows and fail CP-2. Delete it from T045h's exclusion list. It has no create path, so it will measure as lost and belongs on the FR-194 ledger, not in an exclusion.

R3. Absorb T069 entirely into T045h as one atomic change. Explore item 5 shows CP-4 (floor and additions overlap), CP-1 (inventory TABLE 1/2) and the pinned count all raise at run time, and no test cross-checks them. The change must include:
- the coverage-floor additions;
- removal of the three CENSUS_ADDITIONS owed_to_035 entries;
- TABLE 1 rows in object-inventory.md;
- a bump of REQUIRED_CLASS_COUNT (72) and its test pins, since seven IN classes net +4 over the three moved;
- a new CoverageFloor exclusion field with non-empty reason and overlap checks. T045h is therefore not "contract-only", and its task text must say so.

R4. Categories (each row needs a TABLE 1 entry, not TABLE 2-only):
- CmTranslation: two categories, `stems` (ExampleOperations) and `texts` (SetFreeTranslation/SetLiteralTranslation). Use the real category_vocabulary names. The explore report says "stems/affixes", so check that name.
- PhCode: no longer carried by nothing. Map it to the phonemes category (`_wire_phoneme_codes`, categories.py:16283, T121). Correct the stale object-inventory.md lines :202, :300 and :407. It is not categoryless.
- MoAffixProcess: categories `stems` and `affixes` (both its LexEntry forms and compound Linker owners), per the owning category names.
- FsComplexValue: same categories as FsFeatStruc, i.e. the inflection-feature and natural-class owners.
- PhIterationContext and PhPhonRuleFeat: phonological-rules category.
- CmPerson: the possibility-list category.
- If any IN class turns out to have no create site, use `categories: []` plus an `unmapped_reason`. That breaks the pinned "ten unmapped" test, so update it.

R5. Matching:
- Data needed: per-loss drop records joined on (class, field_name, guid) carrying the reason string, plus the signature set with compiled patterns.
- A ledger entry is refused if any measured loss for its exact (class, field) has a joined drop record whose reason re.search-matches any signature (IGNORECASE, as guards.py:874 does). Refusal is entry-level, because the entry is the exact pair.
- A consumed loss is refused by the same test, applied before consumption. Signatures take precedence over the ledger, as the JSON states, which the matcher does not yet implement.
- A loss with no drop record is a silent engine gap. It is ledger-eligible, with a recorded "no-reason" flag.
- EBS-001 matches "#\d+", so a reason that cites an issue is itself a signature hit.

R6. Fail-closed. If any ledger entry exists and its issue state is unverifiable (no network, gh missing, API error, rate limit), the entry is invalid, and the run gets ALLOWLIST_INVALID (exit 8). The message must distinguish "unverifiable" from "closed". Record the check time and issue state per entry in the artifact. An EMPTY ledger does no check and makes no network call.

R7. The ordering is sound only with explicit markers. Without the T045d reader, the new classes land in `never_attempted` (reports_clean=False). Minimum markers:
- Each IN class with no field reader is reported "unmeasured", never clean or covered. This covers PhCode, CmTranslation, MoAffixProcess and the other IN classes, until the reader lands.
- The artifact's per-field loss section says "not measured" rather than "0 lost / 0 unexplained".
- T045g's stale-entry rule stays dormant, and the empty ledger is labeled "unseeded, no loss data", not "no gaps".
- Seeding the ledger is blocked until T045d.
- The coverage count and the claim that the floor covers the classes owned by in-scope objects must say "listed" not "compared".
