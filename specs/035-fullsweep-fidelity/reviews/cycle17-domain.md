*Saved verbatim by the main session from lex-domain's returned report.*

# Cycle 17 -- lex-domain: CmDomainQ / CmPerson census scope

SUMMARY: Both classes are shipped template furniture, not transfer losses. The 7938 -> 0 GUID overlap for CmDomainQ is a measurement artifact. Move both out of required into excluded_present_unmeasured, with a natural-key guard for CmDomainQ and a GUID-and-content guard for CmPerson.

Basis: your evidence plus FLEx domain knowledge. I read no files and ran no live checks.

CmDomainQ
(1) Stock template content (mixed only in principle). It is owned by CmSemanticDomain.Questions and comes from the shipped list. CmSemanticDomain keeps stable list GUIDs, which is why the 1792 domains match and skip. Question GUIDs appear to be minted per project at list import, so disjoint GUIDs are expected. Equal counts (7938 = 7938) support this; I did not confirm the minting mechanism.
(2) GUID is the wrong comparison. Use the natural key (owning domain GUID, ordinal, question text in the analysis writing system), and use it only as a guard.
(3) A 7938 -> 0 overlap is a measurement artifact, not a loss.
(4) Disposition text: "excluded_present_unmeasured: CmDomainQ is stock semantic-domain furniture owned by CmSemanticDomain.Questions. Question GUIDs are minted per project at list import, so cross-project GUID overlap is meaningless. Guard: per owning domain, the target question count and ordered text must equal the source. A count mismatch or text divergence is reported as user-authored content, not as a transfer loss."
Authored versus stock: an authored question sits on a stock domain but adds to its count or differs in text from the pristine template. Compare against the untouched Target restore, or a freshly created project.
Bearing of #305: it concerns alternatives, not object identity, so it does not move CmDomainQ back into required. It does bear on Questions content. The pilot's "both-differ" order finding on Questions (1785) and any missing fr/es/zh-CN alternatives on question text and example fields belong to #305's property-level fidelity measure, not to a CmDomainQ class census. The exclusion must not hide the order defect, so the natural-key guard must check order. The skipped 1792 domains not receiving their alternatives is a real defect under #305.

CmPerson
(1) Template furniture. There is 1 object per project with an identical GUID in each, like the CmAgent precedent.
(2) GUID identity is valid here, because the GUIDs are identical.
(3) Not applicable. Nothing was lost or needs creating.
(4) Disposition text: "excluded_present_unmeasured: the default CmPerson is stock project furniture, GUID-identical across projects. Guard: source GUID set is a subset of the target GUID set, or the surplus is reported as authored."
Authored versus stock: a GUID absent from the stock GUID, a changed name, or a person referenced by notebook records (Researcher, Participants, Confidence). A user-authored person would be real content, and no create site exists, so it would be a genuine gap.

census.py: NEVER_CREATED is the wrong label, because these are not uncreatable by design. If the required list is driven by census.py, implementing this needs a census.py change. That is deferred. Record the ruling in tasks.md and coverage-floor.json only.

Evidence gaps for a live check:
* The stock CmPerson GUID and name in a fresh project.
* Whether Ejagham Mini's CmDomainQ text and order are pristine.
* Whether Target's CmDomainQ question text carries fr/es/zh-CN alternatives.
