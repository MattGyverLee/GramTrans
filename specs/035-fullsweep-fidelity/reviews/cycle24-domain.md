*Saved verbatim by the main session from lex-domain's returned report.*

# Cycle 24 domain review: T073 (CmDomainQ and CmPerson census scope)

Basis: I read the T073 entry in tasks.md and the coverage.py readers (reports_clean, status_for, present_unmeasured). The cycle-18 evidence is taken as quoted in T073. I did not open the cycle-17 and cycle-18 review files, coverage-floor.json or out_of_scope_predicate directly. I ran no live checks. The CmDomainQ field list in item 2 is from memory of the LCM model and must be confirmed via FLExToolsMCP before coding.

## 1. Choose (a): a new floor disposition
I agree with the main session.
- excluded_present_unmeasured has an enforced meaning: listed, not compared, never clean (reports_clean is False while present_unmeasured is non-empty). Under (b), a class that a guard did compare would still read "present-unmeasured". That is self-contradicting and hides that the guard ran.
- The R7 guard _require_in_scope exists so payload_equal never gives a verdict for an OUT class. Under (b) a side channel of "OUT but compared" is a drift risk into the plane-1 path. A separate disposition removes it.
- List name in coverage-floor.json: excluded_template_furniture_natural_key. It is not NEVER_CREATED (these classes are not uncreatable by design), and it does not reuse excluded_present_unmeasured.
- Coverage status token: NATURAL_KEY_MEASURED. It is distinct from attempted_and_clean, present-unmeasured and not evaluated.
- CmDomainQ reason: "Template furniture: question GUIDs are minted per project at list import so identity pairing cannot match; measured per owning CmSemanticDomain by count, order and shared-writing-system text; engine has no create site."
- CmPerson reason: "Stock template furniture with a GUID-identical default user; measured as source GUID set subset of target GUID set; engine has no create site."
- A class whose natural-key sub-check did not run or errored must fall back to "not evaluated", never NATURAL_KEY_MEASURED.
- reports_clean should require that the sub-check ran for every class on the new list and found no divergence (item 4).
- The FR-136 validator must require each class to be on exactly one list.

## 2. The CmDomainQ measure
Pair by owning CmSemanticDomain GUID (identical across all 1,785 domains). Never key on the question GUID.
Fields (confirm via MCP):
- Question (multistring): always compared.
- ExampleWords: compare only if confirmed as a multistring on CmDomainQ.
- ExampleSentences: if confirmed as a sequence, compare count and shared-ws text.
- Drop any field that turns out not to be text rather than guessing.
Normalisation: compare only writing systems present on BOTH sides; trim and NFC-normalise, no case-folding; treat empty the same as absent. Each question's key is its tuple of (ws, text) over the shared writing systems in sorted-ws order. Handle duplicates as multisets.
Classification per domain, in this order:
1. Count differs: EXTRA_QUESTION / MISSING_QUESTION (record the keys on each side).
2. Count equal and sequences identical: clean.
3. Count equal, multisets equal, sequences differ (same texts at different ordinals): ORDER_DIVERGENT.
4. Count equal, multisets differ: TEXT_DIVERGENT, with the changed keys. If a text change and a reorder coexist in a domain, report TEXT_DIVERGENT.
The artifact carries counts by kind plus a bounded sample, with the full list in a side file.

## 3. Source-only writing-system alternatives
Report as a separately counted item, SOURCE_ONLY_WS, with per-ws counts (Mini: fr 7,933, es 5,929, zh-CN 4,384, against en-only Target).
- It is not asserted to be #305-class loss. #305 is the engine failing to carry content it has a create or apply site for, and here there is no create site. A template-version difference or user-added translation is likelier, but the evidence cannot distinguish them, so claim neither.
- It is never read as equal: content present on only one side is not carried.
- It is not a failing finding: that would fail every richer-template source on something no engine task can fix.
- It lowers reports_clean (item 4). Artifact field: source_only_ws_alternatives, kept separate from the text-divergence count.

## 4. Verdict effect: (ii)
Use (ii), a report-only AUTHORED_NOT_CARRIED status that lowers reports_clean but does not fail the run.
- The engine has no create site by design, so a failing verdict would pressure nobody to fix a defect and would push people toward allowlisting. T073 itself says "authored, not loss".
- Lowering reports_clean preserves the never-silently-clean invariant (FR-137).
Sub-kinds under AUTHORED_NOT_CARRIED: EXTRA_QUESTION, MISSING_QUESTION, TEXT_DIVERGENT, ORDER_DIVERGENT, SOURCE_ONLY_WS, EXTRA_PERSON, PERSON_NAME_CHANGED, PERSON_MISSING_IN_SOURCE.
Caveat: ORDER_DIVERGENT (same texts, different ordinals) is not authored in the same sense as a new question. Keep it a distinct sub-kind and never merge it into an authored-question count, because it is the signal #305 cares about.
Be explicit in T073 that today reports_clean only lowers a flag and nothing on the project path turns it into a verdict. Do not invent a verdict path. Wiring AUTHORED_NOT_CARRIED into a verdict belongs to T074 or later.

## 5. The CmPerson measure
- Core check: source CmPerson GUID set is a subset of the target GUID set. A source GUID absent from the target is EXTRA_PERSON (authored), for example Mbugwe's non-stock persons.
- PERSON_MISSING_IN_SOURCE is reserved for a stock target person absent from the source. Target surplus over the source is not otherwise reported.
- Also report a changed Name on a shared GUID as PERSON_NAME_CHANGED, on Name and the primary-ws form only, not every field.
- Notebook references: no new walk. Add a reference count as context only if the census already surfaces it cheaply.

## 6. The cycle-15 "both-differ" order finding on CmSemanticDomain.Questions
Not resolved by this task, and I do not rule it resolved.
- It is plausibly an artifact of comparing GUID-disjoint ordered reference lists, but that is unverified.
- A clean natural-key order result supports the artifact explanation but does not retire the pilot finding by itself.
- Any change to how plane-1 treats CmSemanticDomain.Questions (for example excluding the field from GUID-identity order comparison) stays with #305 or the field-plane owner. T073 acceptance should record the finding as still open pending that owner.
- If the natural-key check finds ORDER_DIVERGENT on real data, the #305 owner gets that signal, so the exclusion cannot hide the order defect (as T073 requires).

## 7. Feature 038 (shared Lib/census.py)
Dropping both classes from 038's required list is the right outcome, with an advisory row kept.
- REQUIRED_CLASS_COUNT goes from 80 to 78. The inventory rows leave TABLE 2 (the derivation source) and move to a labelled non-derivation section, "Template furniture, natural-key measured (advisory)", so 038's derivation reads only TABLE 1 and TABLE 2.
- 038 must not demand an object inventory for classes with no create site and no GUID accounting. The advisory section keeps them visible without counting them.
- Teach census.py (and debug/fullsweep/coverage.py and census.py) the new list name, or the derivation will silently ignore the classes.
- Atomicity (Option A): coverage-floor.json, census.py, object-inventory.md and the tests land together on the worktree branch and merge as one unit, so main never goes red. The 038 census tests on main must still pass.

## Summary of rulings
| # | Ruling |
|---|---|
| 1 | (a): list excluded_template_furniture_natural_key, status NATURAL_KEY_MEASURED |
| 2 | Per owning domain GUID: count, order, Question text on shared ws (plus ExampleWords/ExampleSentences if confirmed as text); kinds EXTRA/MISSING, ORDER_DIVERGENT, TEXT_DIVERGENT |
| 3 | SOURCE_ONLY_WS: separately counted, report-only, never equal, not asserted to be #305 loss |
| 4 | (ii) AUTHORED_NOT_CARRIED, lowers reports_clean, no failing verdict; ORDER_DIVERGENT stays a distinct sub-kind |
| 5 | Source GUID subset of target; changed Name on a shared GUID also reported; no notebook walk |
| 6 | Not resolved here; stays with #305 or the field-plane owner |
| 7 | Required list 80 to 78; advisory inventory section outside the derivation |
