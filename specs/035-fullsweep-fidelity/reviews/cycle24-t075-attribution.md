# Cycle 24 (T075): attribution of the post-T045g live baseline -- CATEGORY-COVERAGE and NO-EXTRA

Branch `035-t075-baseline-attribution` (base main 0187cca). Read-only analysis. No code
changed, no live transfer run, no FieldWorks project opened through LCM.

## Verdict

**Every item is attributed.** 0 of 12 categories and 0 of 206 objects are unattributed.

| Guard | Items | Harness coverage gap | New defect | #305 | #306 | T072 | T073 |
|---|---|---|---|---|---|---|---|
| CATEGORY-COVERAGE | 12 categories | **12** | 0 | (hidden loss under 1) | (hidden loss under 1) | 0 | 0 |
| NO-EXTRA | 206 objects | **134** (ReversalIndexEntry) | **72** (CmTranslation) | 0 | 0 | 0 | 0 |

- No CATEGORY-COVERAGE failure is a transfer defect. All 12 come from how the guard
  decides "enabled" and "measured". Two of them sit over real losses that are already
  measured somewhere else: `custom_fields` over #306 and `writing_systems_check` over #305.
- NO-EXTRA is the mirror image of 207 `absent-from-target-with-no-explanation` findings
  (72 CmTranslation and 135 ReversalIndexEntry). Those same objects are also in
  TOTAL-ACCOUNTING's `unaccounted` list. **Do not add the two guards together.**
- Neither guard is owned by #305, #306, T072 or T073. The task text guessed that those four
  "plausibly explain much of TOTAL-ACCOUNTING". That holds for TOTAL-ACCOUNTING, which is
  out of scope here, but not for these two guards.
- **#305 is CLOSED on GitHub, but its fix never landed.** See section 4.

## 1. Evidence base and provenance

| Item | Value |
|---|---|
| Artifact | `C:\Users\thoua\AppData\Local\Temp\c23-live\artifacts\Ejagham Mini.json` (cycle 23 run, see `cycle23-verification-live.md`) |
| Artifact sha256 | `75442db934927bc35213c58469a6e182505acb3e972fe2ed3419e301797bb93a` |
| revision_pair | gramtrans 7f6254c (dirty flag set; cycle 23 records that the committed code ran, not the concurrent working-tree edits), flexicon 43ce68e (dirty) |
| Verdict / status | UNEXPLAINED_LOSS / failed, phase_reached restore_final, errors [] |
| Source fwdata parsed | `C:\ProgramData\SIL\FieldWorks\Projects\Ejagham Mini\Ejagham Mini.fwdata`, sha256 `d5bb4d32...ed9e4`. This **equals** the artifact's `source_fingerprint_before.content_sha256`, so the XML counts below are counts from the same source the run read. |
| Target post-transfer state | Gone. The run ended with restore_final, so nothing was re-measured on the target. Target-side facts come from the artifact only. |
| FLExToolsMCP | Down this session (connection closed). Source facts come from a direct XML read of the fwdata (`iterparse` over `<rt>`), with no LCM open and no lock. flexicon internals were **not** inspected (CLAUDE.md rule). Where a claim depends on them it is marked unverified. |

**Cycle 20 vs cycle 23.** Both guards are identical across T072: 206 extras, and the same
12 categories in the same order. Cycle 20 (0f31696, the artifact named by the T075 text)
reported 206 and the same list. Cycle 23 (post-T072) is used as the primary evidence because
it is newer and its artifact is still on disk. The cycle 20 artifact path is truncated in its
doc (`...\scratchpad\c20-live`). TOTAL-ACCOUNTING moved 13,054 -> 13,037 and bucket counts
moved slightly (transferred_equal 1,471 -> 1,487). Neither number is in T075's scope.

Analysis scripts lived outside the tree, in `%TEMP%\t075\` (keys.py, g.py, ne.py, ex.py,
cp.py, em.py, own.py, rie.py, rie2.py, chk.py, chk2.py).

## 2. CATEGORY-COVERAGE: 12 enabled-but-unmeasured categories

**Mechanism.**
- "Enabled" is **every `GrammarCategory` enum member** (30):
  `tests/integration/harness/full_run.py:62-90` (`build_full_selection`), recorded at
  `debug/run_fullcopy_sweep.py:1222-1224`.
- "Measured" is a category with at least 1 comparison through the T045e class-to-category
  join (`debug/run_fullcopy_sweep.py:808-816`).
- The guard (`guard_category_coverage`, `debug/fullsweep/guards.py:375`; the computation is at :401-420) computes `enabled - measured - excluded`.
- `contracts/class-category-map.json` already **declares** 8 of the 12 as
  `categories_without_in_scope_class`, each with a reason. Two reason groups share that list: (a) `phase0-surface-category-not-in-full-run-dispatch` (entry/sense/msa/allomorph) and (b) `no-lcm-object-created` / `configuration-artifact-not-an-lcm-object`. `coverage.py:949-1099` loads that
  declaration, and the artifact republishes it as `comparisons.category_projection.categoryless_categories`.
  But **the guard never reads it** (grep: no consumer in `guards.py`).
- The other 4 categories have classes, but every one of those classes is absent from the
  source. That is corroborated by `distortion.empty_measurements` (outcome `absent-or-null`
  plus a raw `.fwdata` scan, EMPTY-CORROBORATION = pass), and the guard does not consume that
  outcome either.

| # | Category | Group | Cause | Evidence | Real loss hidden underneath? |
|---|---|---|---|---|---|
| 1 | allomorph | (a) phase-0 surface | **Harness gap**: enabled from the enum, never dispatched by a full run | map: `phase0-surface-category-not-in-full-run-dispatch`; absent from `transfer.py:593-631` `_LEAF_DISPATCH_CATEGORIES`; MoStemAllomorph/MoAffixAllomorph are measured under `stems`/`affixes` (per_category classes lists) | No. Allomorph field loss (Form, Allomorph Comment) is measured on the classes. |
| 2 | entry | (a) | **Harness gap**, same as 1 | same; LexEntry measured under affixes/stems (252 objects) | No |
| 3 | sense | (a) | **Harness gap**, same as 1 | same; LexSense measured under affixes/stems (250) | No |
| 4 | msa | (a) | **Harness gap**, same as 1 | same; MoStemMsa/MoInflAffMsa measured under affixes/stems/adhoc_compound_rules | No |
| 5 | custom_fields | (b) no LCM object | **Harness gap**: declared categoryless, but the guard ignores the declaration | map: `no-lcm-object-created` (`categories.py` custom_fields executor is a no-op; schema made in `api._ensure_custom_fields`) | **Yes: #306.** Measured on the owning classes: `LexSense."Target Equivalent"` DISTORTED 27/27; `MoStemAllomorph."Allomorph Comment"` 7 and `MoAffixAllomorph` 2 (= 9, which confirms #306's unverified "9 in Mini"). Custom-field **definitions** are not compared by the field plane. |
| 6 | pos_inflectable_feats | (b) | **Harness gap**, same as 5 | map: `no-lcm-object-created` (reference wiring into POS.InflectableFeatsRC). `per_class.PartOfSpeech.fields.InflectableFeats` performed 20, findings 0. Source has 6 `<InflectableFeats>` | No. The wiring is measured and clean. Side note: PLAN-CONSERVATION shows planned 13 / accounted 0 for this category. That is a counter-folding issue for PLAN-CONSERVATION, not loss. |
| 7 | exception_features | (b) | **Harness gap**, same as 5 | map: `no-lcm-object-created`. Source has **0** `<ExceptionFeatures>` (fwdata grep), so nothing existed to wire | No (empty in source). Observation: `ExceptionFeatures` is not among the PartOfSpeech fields the field plane compared, so on a source that has some it would be unmeasured. Not verified why (flexicon surface, MCP down). |
| 8 | writing_systems_check | (b) config artifact | **Harness gap**, same as 5 | map: `configuration-artifact-not-an-lcm-object` (TABLE 4, FR-185 decision) | **Yes: #305.** `writing_system_mapping` maps only en/etu, `to_create: []`. Findings carry 4,368 fr / 3,789 es / 2,183 zh-CN / 122 etu-fonipa / 96 etu-x-Eastern alternatives, identical to #305's own table. (A raw text match gives 100 for etu-x-Eastern, but 4 of those are `[ws=etu-x-Eastern]` tags embedded in en/etu strings, not alternatives; QC correction.) Drops: `source writing system '9990000xx' absent in target` 355. |
| 9 | inflection_classes | (c) source-empty | **Harness gap**: a corroborated source-empty category is reported as never measured | only mapped class MoInflClass: `absent-or-null`, corroborated | No (empty in source). |
| 10 | phonological_rules | (c) | **Harness gap**, same as 9 | all 11 mapped classes (PhRegularRule, PhMetathesisRule, PhSegmentRule, PhSegRuleRHS, PhPhonRuleFeat, PhFeatureConstraint, PhIterationContext, PhSequenceContext, PhSimpleContextBdry/NC/Seg) `absent-or-null`, corroborated (joined programmatically against the map) | No (empty in source). |
| 11 | stem_names | (c) | **Harness gap**, same as 9 | MoStemName `absent-or-null`, corroborated | No (empty in source). |
| 12 | strata | (c) | **Harness gap**, same as 9 | MoStratum `absent-or-null`, corroborated | No (empty in source). |

**Domain ruling (lex-domain, this cycle; MCP down, so from domain knowledge):**
- (a) The four are not categories a FLEx user picks. Their disposition is
  "covered-via-parent": neither measured nor excluded.
- (b) Their disposition is "no-object category". The category-level "unmeasured" is a
  reporting gap, not a coverage hole, for #306 values and InflectableFeats. It stays a real
  hole for custom-field **definitions** and WS configuration, which no plane compares.
- (c) These are genuinely enabled categories. Their disposition is "enabled, source-empty,
  corroborated", and the run does **not** demonstrate fidelity for them. A corpus that
  carries phonological rules, strata, stem names and inflection classes is needed before
  coverage is claimed.
- The guard needs distinct counted states (FR-136): measured, and the three non-success
  sub-states (a)/(b)/(c), each distinct from never-attempted.

**The FR-137 trap, for whoever implements this.** Do **not** resolve these by recording them
as excluded. Under FR-137 any exclusion makes the run reduced-coverage forever, and FR-137's
closing clause forbids "fixing" the guard into success. The new states must be counted and
published separately and never folded into "measured". Whether the guard **passes** when the
only gaps are (a)/(b)/(c) is a lead/domain decision. The domain expert recommends that only
never-attempted fails. That needs an explicit ruling against FR-137's wording before
anything is coded. -> follow-up **T076**.

## 3. NO-EXTRA: 206 newly-present objects with no source object

**Mechanism.** `distortion.extras` (`debug/fullsweep/distortion.py:253-395`) walks
target -> source over `(after - before)` per class. It traces **by GUID equality only**
(`:362`), and the live driver supplies no identity-remap record
(`field_reader.py:94-104`: `build_field_plane` passes `remap_record=None`).
`extras_examined` 2,695; untraceable 206; tool-owned duplicates 0.

| Class | Untraceable | Source (fwdata) | Target new (written_classes) | Cause | Evidence |
|---|---|---|---|---|---|
| CmTranslation | **72** | 72, **all owned by LexExampleSentence**, 1 per example, Type d7f7164a... (Free translation) | 72, traceable 0 | **New defect.** Example translations are recreated with fresh GUIDs. CmTranslation is in the coverage floor (T045h) and **not** on the natural-key roster, so no identity basis admits the substitution. | The 72 parent LexExampleSentence kept their source GUIDs (extras by_class: new 72, traceable 72). `LexExampleSentence.Translations` DISTORTED 72/72 ("set membership differs", source GUID vs new GUID). 72 `absent-from-target` CmTranslation findings. No drop record names either class. `owned.py:10-26`: flexicon `ExampleOperations` Get/ApplySyncableProperties owns `TranslationsOC` end to end. **Unverified** (MCP down): whether that flexicon path can carry or accept a GUID. **Unverified**: translation *content* equality, because the target is restored and CmTranslation has no per_class comparison row (0 pairs). |
| ReversalIndexEntry | **134** | 145 = 135 top-level (owner: the 'en' ReversalIndex, 135 distinct forms, none formless) + 10 sub-entries | 144 = 134 untraceable + 10 traceable | **Harness coverage gap.** Top-level entries are matched by natural key by design. The roster admits RIE on (index, form, parent). `reversals.py:707-735` says `ReversalEntries.Create` has no guid parameter. The harness cannot trace them because the live run produces no identity-remap record. | All 10 traceable are exactly the 10 source **sub-entries** (owner class ReversalIndexEntry). All 135 non-traced sources are top-level. Same root as T072's 10 FR-085 OwnerPlacement refusals (all ReversalIndexEntry). The 3 FR-085 **link** refusals in the same run are on **LexEntryInflType** links, also a roster class, so they share the root but not the class. `accounting.counts.identity_substitution` is 0. |

**Domain ruling (lex-domain, this cycle):**
- **CmTranslation is a real defect.** S/R / FLEx Bridge merge on object GUID.
  The model does not guarantee that (example, Type) is unique, because `TranslationsOC`
  is a collection. Whether it is unique in practice is unverified; Ejagham Mini has exactly
  1 per example. (The domain agent's argument that "several translations of one type"
  exist per WS does not hold, since a CmTranslation is a multistring, so it is not relied
  on.) The parent is preserved while its children are regenerated. So keep it off the
  roster.
- The fix belongs where `TranslationsOC` is owned, in flexicon ExampleOperations
  (emit/consume per-translation GUIDs, then a GUID-preserving create, then a floor bump).
  GramTrans should not work around it in `owned.py`.
- **ReversalIndexEntry: natural key is the accepted basis.** The gap is the missing remap
  record. The sub-entry/top-level asymmetry is a latent weakness (S/R identity). A future
  flexicon `ReversalEntries.Create(guid=)` would let the roster entry retire. Document it
  for now, do not file it as a bug.

**Out of NO-EXTRA scope, noted so nobody re-derives it.** 135 top-level source entries but
134 created. The probable missing one is `bda357d5-525a-43ed-9e17-eb6b017dfd2a`
"POSS 3S CLS1": the only top-level source entry with 0 senses **and** 0 sub-entries (the
other 7 sense-less entries have sub-entries). The reversal walk is closure-scoped
(`reversals.py:13-15`). It has no drop record. **Unverified**, since the post-transfer
target is gone. It belongs to TOTAL-ACCOUNTING (a closure-scope "not created" outcome should
be counted, not silent). Also out of scope: the second source ReversalIndex ("French", ws
`fr`, 0 entries) is absent from the target. That falls under #305 (fr is a stored-inactive
WS) and the TOTAL-ACCOUNTING `ReversalIndex` 2 rows.

## 4. #305: closed by accident, fix not landed

- #305 was created 2026-12-08T17:24Z. It was **closed 7 minutes later by commit 426c92e**,
  a docs-only bookkeeping commit (STATUS.md, `.crew-handoff.json`, tasks.md). Its subject
  "UD-1/UD-2 decided as transfer **fixes #305**/#306" hit GitHub's `fixes #N` closing
  keyword (issue timeline: event `closed`, commit_id 426c92e). #306 was not closed because
  only the first number after the keyword is parsed.
- No commit on main touches `src/` after 2026-12-07 (`git log main --since=2026-12-01 -- src/`).
  The latest WS work (b22a99b, 1061e34, 2026-10) predates the issue.
- The loss is still live in the post-T072 artifact: the counts in section 2 row 8 match the
  issue's own table. `field_plane.source.writing_systems` = [en, etu].
- **Recommendation (the user's action, not taken here):** reopen #305. Suggested comment:
  "Reopened: closed by keyword parse of docs-only commit 426c92e ('transfer fixes #305');
  no fix has landed. Still reproduces post-T072 (cycle 24 T075 report)." Future bookkeeping
  commits should not write "fixes #N" for a decision record.

## 5. Proposed new GitHub issue (DRAFT, not filed; needs user approval)

Only one item is a new product defect. The harness gaps are 035-internal and go to tasks
(section 6), not issues.

**Title:** Example translations (CmTranslation) are recreated with fresh GUIDs on transfer; parent example GUID preserved

**Body:**

> ### Observed
> 035 full sweep, Ejagham Mini -> restored Target (cycle 23 artifact, cycle 24 T075 report
> `specs/035-fullsweep-fidelity/reviews/cycle24-t075-attribution.md`):
> - Source: 72 CmTranslation, every one owned by a LexExampleSentence (1 per example,
>   type Free translation).
> - Target: all 72 LexExampleSentence arrive with their source GUIDs. Their 72 CmTranslation
>   children arrive with **new** GUIDs (0/72 source GUIDs present).
> - Field plane: `LexExampleSentence.Translations` DISTORTED 72/72 (set membership differs).
>   NO-EXTRA: 72 untraceable CmTranslation. 72 absent-from-target findings. No drop record.
>
> ### Why it matters
> Object GUID is LCM identity. Send/Receive (FLEx Bridge) merges on it, so a later merge
> between source and target sees two different translations of the same example.
> CmTranslation is in 035's coverage floor (T045h) and is deliberately not on the
> natural-key roster. The model does not guarantee that (example, type) is unique
> (`TranslationsOC` is a collection; Ejagham Mini happens to have 1 per example).
>
> ### Cause (to confirm via FLExToolsMCP)
> GramTrans does not create these itself. `src/gramtrans/Lib/owned.py:10-26`: flexicon
> `ExampleOperations.GetSyncableProperties` / `ApplySyncableProperties` own `TranslationsOC`
> end to end. Presumably the apply path creates each CmTranslation without a GUID.
> Not yet confirmed against flexicon.
>
> ### Fix
> - flexicon: emit per-translation GUIDs from `ExampleOperations.GetSyncableProperties`, and
>   create via a GUID-preserving path (`_CreateWithGuid`, as in flexicon PR #239) in
>   `ApplySyncableProperties`, keeping the Type. A companion flexicon issue is likely needed.
> - GramTrans: bump the `pyflexicon` floor. No workaround in `owned.py`.
> - Check the sibling: `StTxtPara.TranslationsOC` (texts path) for the same pattern.
> - Acceptance: the 035 sweep on Ejagham Mini -> Target shows NO-EXTRA 0 for CmTranslation
>   and `LexExampleSentence.Translations` 0 DISTORTED.

## 6. Follow-up tasks added to tasks.md

- **T076** (harness, `debug/`): CATEGORY-COVERAGE distinct counted states for
  (a) covered-via-parent, (b) declared categoryless, (c) corroborated source-empty. This
  needs a lead/domain ruling against FR-137 first, and must never use exclusion. It
  resolves all 12.
- **T077** (harness, `debug/`): the live driver produces an identity-remap record for
  natural-key roster classes, consumed by `distortion.extras`, `accounting`
  (IDENTITY-SUBSTITUTION) and OwnerPlacement, for every roster class with a declared key.
  It resolves the 134 RIE extras and T072's 10 RIE refusals, and (through the
  LexEntryInflType key) the 3 FR-085 link refusals.
- The CmTranslation defect waits on the user's approval of the draft issue above.
- Reopening #305 is the user's action.

## 7. QC (this cycle)

An independent general-purpose QC agent re-derived every number from the artifact and the
fwdata with its own scripts. It confirmed 206 = 134 + 72, the 10 traced RIE = the 10
sub-entries, the 8 + 4 category split, all cited counts and hashes, and the #305 close by
426c92e. Corrections it raised are applied here and in tasks.md: etu-x-Eastern 96 (not 100);
134 of 135 top-level RIE recreated; (a) and (b) share the categoryless list, so they are
defined by reason; the 3 link refusals are LexEntryInflType; guard line cite. One point was
raised as debatable: whether group (c), source-empty, is a "harness gap". It is kept, because
the guard reports "never measured" for a category that was corroborated empty, and FR-136
wants that as its own state. The run still proves nothing for those categories.

## 8. Still unknown

- Whether flexicon's ExampleOperations can accept a GUID for CmTranslation, and the exact
  flexicon site (FLExToolsMCP down).
- CmTranslation content equality in the target (target restored; there are no pairs to
  compare).
- That the missing 135th reversal entry is "POSS 3S CLS1" (probable, not verified).
- Why `PartOfSpeech.ExceptionFeatures` is absent from the compared field surface (moot on
  Ejagham Mini, 0 in source).

No fresh post-transfer artifact was needed. If one is wanted later (for example to confirm
the 135th entry), the cycle 23 command is in `cycle23-verification-live.md` ("What was run").
It **writes** to Target and must not be run while T073/T074 may be using Target.
