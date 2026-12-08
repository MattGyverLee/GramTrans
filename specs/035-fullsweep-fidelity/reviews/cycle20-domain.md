*Saved verbatim by the main session from lex-domain's returned report.*

# Cycle 20 domain ruling: coverage-floor disposition of 45 unlisted classes

**Headline.** I found exactly one create site among the 45 classes: **FsOpenFeature**, at `src/gramtrans/Lib/categories.py:1871-1904` (`IFsOpenFeatureFactory`, issue #29). Putting it OUT as furniture would be dishonest. The other 44 have no create or write site. I grepped `Lib/`, the rest of `src/`, and `*Factory` names for all 45.

Two near-misses are reads, not writes:
- **PhPhonemeSet** is only parked in the docstring at `categories.py:16043`. `categories.py:16199-16203` reads the target's existing `PhonemeSetsOS[0]` as owner of created phonemes. It skips if the target has none.
- **FsFeatureSystem**, **LangProject**, **LexDb**, **MoMorphData** and **PhPhonData** are only used as owners of in-scope objects (`categories.py:2119`, `3316`, `4671`, `5751`, `10885`). They are never created.

I did not scan `owned.py` separately beyond the `src/` grep. It returned no hits.

**Evidence status.** Dispositions for CmRow, CmCell, CmFilter, CmOverlay, CmResource, StStyle, VirtualOrdering, the Scr*/Pub*/Rn* family and the annotations come from my knowledge of the LCM schema, not from this repo. Nothing in the repo contradicts them. The settling checks are listed under "Unsure" below.

| class | disp | reason string for JSON | create site |
|---|---|---|---|
| LangProject | a | Project singleton, one per project; identity differs per project so absence by GUID is expected. Owns the in-scope lists and feature systems, which are measured through their own classes. | no |
| LexDb | a | Project singleton, one per project; identity differs per project. Owns Entries, MorphTypes, VariantEntryTypes, ComplexEntryTypes, References and Appendixes, which are measured through their own classes. | no |
| MoMorphData | a | Project singleton, one per project; identity differs per project. Owns the in-scope AdhocCoProhibitions, CompoundRules and ProdRestrict items, which are measured through their own classes. | no |
| PhPhonData | a | Project singleton, one per project; identity differs per project. Owns the in-scope phonemes, natural classes, environments, contexts and rules, which are measured through their own classes. | no |
| PhPhonemeSet | a | Project-level phoneme container (one per project). The transfer reads the target's first set as owner of created phonemes and never creates one. Phonemes and boundary markers are in-scope and measured. | no (read only, categories.py:16199) |
| FsFeatureSystem | a | The two per-project feature systems (morphosyntactic and phonological; 2 per project). Identity differs per project. Their types and features are in-scope and measured. | no |
| DsDiscourseData | a | Project singleton, one per project; identity differs per project. Owns the in-scope ChartMarkers and ConstChartTempl possibilities (models.py:1713, 1736), which are measured through CmPossibility. | no |
| RnResearchNbk | a | Project singleton container for the research notebook, one per project; identity differs per project. The notebook records it owns are listed under RnGenericRec. | no |
| ScrRefSystem | a | Per-project Scripture reference-system singleton (38 of 38 Scripture projects). Identity differs per project; Scripture is out of the product's scope. | no |
| Scripture | a | Per-project Scripture singleton (38 projects). Identity differs per project. Scripture content is out of the product's scope and no spec covers it. | no |
| CmFilter | b | UI/view furniture: saved browse and filter definitions, 26 in Ejagham Mini. They are not lexical or grammar data and are not transferred. | no |
| CmRow | b | UI/view furniture: filter-criteria rows owned by CmFilter (30 in Ejagham Mini). Not transferred; follows CmFilter. | no |
| CmCell | b | UI/view furniture: filter-criteria cells owned by CmRow (29 in Ejagham Mini). Not transferred; follows CmFilter. | no |
| CmOverlay | b | UI/view furniture: the shipped tagging-overlay definition (1 per project). Not lexical data and not transferred. | no |
| CmResource | b | Shipped default resource record (version tracking for stock lists, 1 per project). Template furniture, not user data. | no |
| StStyle | b | Stock style-sheet furniture (about 54 per project). Custom styles added by users are not transferred, and style names inside rich-text runs are not measured here. Guard: a target style set that does not contain the source style names is reported as authored, not as a transfer loss. | no |
| CmBaseAnnotation | c | User annotation data (Scripture notes, text and chart annotations) that GramTrans does not transfer. No spec covers it; out of product scope. | no |
| CmIndirectAnnotation | c | User annotation data (3 instances in 3 projects) that GramTrans does not transfer. No spec covers it; out of product scope. | no |
| ChkRef | c | Scripture key-terms checking data (1.2M references). Out of the product's scope; no spec covers it. | no |
| ChkRendering | c | Scripture key-terms rendering data. Out of the product's scope; no spec covers it. | no |
| CmMediaURI | c | Media-file link records. Media is not transferred by GramTrans. Confirm whether the CmFile and media spec covers them (see Unsure). | no |
| DsConstChart | c | User discourse-chart data (constituent charts over texts). Not transferred; no spec covers it; out of product scope. Its template possibilities are measured through DsDiscourseData. | no |
| ConstChartRow | c | Discourse-chart rows (user data). Not transferred; no spec covers it. | no |
| ConstChartWordGroup | c | Discourse-chart word groups (user data). Not transferred; no spec covers it. | no |
| ConstChartTag | c | Discourse-chart tags (user data). Not transferred; no spec covers it. | no |
| ConstChartClauseMarker | c | Discourse-chart clause markers (user data). Not transferred; no spec covers it. | no |
| ConstChartMovedTextMarker | c | Discourse-chart moved-text markers (user data). Not transferred; no spec covers it. | no |
| RnGenericRec | c | Research-notebook records (user data). GramTrans does not transfer the notebook; no spec covers it; out of product scope. | no |
| RnRoledPartic | c | Research-notebook participant roles (user data). Not transferred; out of product scope. | no |
| PubDivision | c | Scripture publication layout. Not transferred; out of product scope. | no |
| PubHeader | c | Scripture publication layout (headers). Not transferred; out of product scope. | no |
| PubPageLayout | c | Scripture publication layout (page layout). Not transferred; out of product scope. | no |
| ScrBook | c | Scripture book content. Out of the product's scope; no spec covers it. | no |
| ScrSection | c | Scripture section content. Out of the product's scope; no spec covers it. | no |
| ScrBookAnnotations | c | Scripture annotation containers. Out of the product's scope. | no |
| ScrBookRef | c | Scripture book reference records. Out of the product's scope. | no |
| ScrCheckRun | c | Scripture check-run records. Out of the product's scope. | no |
| ScrDraft | c | Scripture draft snapshots. Out of the product's scope. | no |
| ScrImportP6Project | c | Scripture import settings (P6). Out of the product's scope. | no |
| ScrImportSFFiles | c | Scripture import file list; it owns CmFile objects (models.py:1231, 1591). The files are listed under CmFile, and the import settings are out of scope. | no |
| ScrImportSet | c | Scripture import settings. Out of the product's scope. | no |
| ScrMarkerMapping | c | Scripture import marker mappings. Out of the product's scope. | no |
| ScrScriptureNote | c | Scripture translation notes (user data). Out of the product's scope; no spec covers it. | no |
| **FsOpenFeature** | **d** | UNMEASURED CANDIDATE for in_scope: the engine CREATES open features (IFsOpenFeatureFactory, issue #29) but no field comparator exists yet; sibling of in-scope FsClosedFeature and FsComplexFeature. Listed, not compared, never reported clean. Follow-up D1. | **yes, categories.py:1871-1904** |
| **VirtualOrdering** | **d** | UNMEASURED CANDIDATE for in_scope: lexical data (the user's custom order of an entry's or sense's virtual lists). Not created by GramTrans today, so a transferred entry loses its custom order. Listed, not compared; never reported clean. Follow-up D2. | no |

**(d) follow-ups**

**D1. FsOpenFeature, promote to in_scope.**
- The classes already in scope are FsClosedFeature and FsComplexFeature (`coverage-floor.json` lines 15 and 17).
- The comparator should measure:
  - **Identity:** the GUID.
  - **Inherited IFsFeatDefn fields:** Name, Abbreviation, Description, Catalog source id, Default value.
  - **Own fields:** WritingSystem (string) and WsSelector (int), which are the only two fields it adds (`categories.py:1865-1866`).
  - **Ownership:** it must sit in the target's `MsFeatureSystemOA.FeaturesOC`.
  - **Links from other objects:** any value-spec or complex-feature reference to it must resolve in the target.
- Name and Abbreviation should be compared with the #305 inactive-alternative rule applied, so stored-but-inactive writing-system text counts as a loss.
- Corpus: only 2 instances in 2 projects, so a synthetic Target fixture is needed.
- Issue #29 (complex/open inflection features) bears directly on this class. I could not check its status. Once the comparator lands, #29 should be linked to the promotion.
- Until then the transfer writes objects the floor does not verify.

**D2. VirtualOrdering, promote to in_scope.**
- The comparator should measure:
  - **Owner:** the source object's GUID.
  - **Field:** which virtual list the ordering applies to.
  - **Order:** the ordered item-GUID list. It must be compared as a sequence, not a set.
  - **Resolution:** every item must resolve in the target.
- Prerequisite: no engine writes this today. The follow-up needs either a create path or an explicit loss record: "custom virtual-list order dropped" rather than a silent pass.
- Corpus: 73 instances in 11 projects, and Ejagham Mini has 1, so a live fixture exists.

**Unsure, and what would settle each**
1. **CmRow, CmCell, CmFilter.** I place the CmRow and CmCell ownership under CmFilter from my recollection of LCM. The counts fit: 30 rows and 29 cells against 26 filters. Settle by reading the owner class (`ICmObject.Owner.ClassName`) of the 59 objects in Ejagham Mini. If either is instead owned by a text or chart, it moves to (c).
2. **StStyle.** Furniture only for the stock set. If the user's custom styles must transfer, this becomes (d) with a style-name and property comparator. Settle with the user's call and a diff of the Target restore against Ejagham Mini style names.
3. **CmBaseAnnotation.** 3555 instances in 44 projects: I assumed they are owned by Scripture or chart data. Settle by checking whether any are owned by a text segment. If so, they are interlinear annotations and need a (d) reclassification.
4. **CmMediaURI.** Settle by checking whether the CmFile and media spec (models.py:1231 context) already covers it. If so, it should be named there rather than reasoned here.
5. **Discourse charts.** Charts are over in-scope texts (spec 026). If a chart-transfer spec exists or is wanted, DsConstChart and the ConstChart* rows move to (d). I found no spec; the user should confirm "out of scope".
6. **ScrImportSFFiles.** It owns CmFile objects that models.py treats as measured. Confirm that CmFile reconciliation does not need this owner to exist in the target.

Per #305 and #306, none of the text in (b) or (c) is declared acceptable loss. The reasons say "not transferred" and "listed, not compared", which is the house wording, and none of them says "lossless" or "clean".
