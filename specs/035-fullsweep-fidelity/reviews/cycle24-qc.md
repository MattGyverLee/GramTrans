*Saved verbatim by the main session from lex-qc's returned report.*

# Cycle 24 QC: T073 (CmDomainQ / CmPerson census scope, option (a))

Reviewer: lex-qc. Branch 035-t073-census-scope, commits abb5d53 / cc6492b / 9406bee.
Method: STATIC READ ONLY. This session had no shell, so I could not run `git diff`, `git show --stat`, pytest, or the recorder. I read the files at HEAD directly. Anything that needs a diff or a run is marked UNVERIFIED below.

**Score: 91/100. Verdict: APPROVE (no P0, no P1).** Two P2 findings and several P3 findings, none blocking. T073 can be ticked once the UNVERIFIED items in section 10 are confirmed by someone with a shell.

## Pattern-Audit Gate
N/A. This is a feature/scope task, not a bugfix.

## Live-LCM Evidence Gate
- Touches an LCM write path: no. The change adds read-only extraction (`FieldReader.read_fields`, `fieldplane` hook) and report-only coverage logic. It touches no Operations class, factory, setter, `BaseOperations` or `FLExProject.py`, and adds no transaction path.
- Evidence artifact: not required. The programmer ran read-only Mini probes (schema, extraction, self-vs-self) and said so honestly.
- Gate status: **PASS** as "Live evidence: N/A (no LCM write call)". The Mini -> Target natural-key comparison is correctly marked NOT verified live. It is a follow-up for the live-run owner, not a QC block, because nothing writes and `reports_clean` feeds no verdict.

## 1. Contract conflict resolved: OK
- **Naming.** The fourth list is `excluded_template_furniture_natural_key`. The status token is `NATURAL_KEY_MEASURED`. No class is labelled "excluded_present_unmeasured with guard". The floor rows and inventory TABLE 5 say so explicitly.
- **R7 for the old list.** `status_for` (coverage.py:681-688) handles template classes before the `excluded_present_unmeasured_names` branch, so OUT = listed and not compared still holds there. The `present_unmeasured` byte-scan loop (coverage.py:879-889) iterates only `floor.excluded_present_unmeasured`.
- **Plane 1 and field plane.**
  - Template classes are not in `in_scope_classes`, so `FieldPlaneComparator._require_in_scope` (fieldplane.py:986) refuses them.
  - `out_of_scope_predicate` (run_fullcopy_sweep.py:519-531) buckets them as "floor list: excluded_template_furniture_natural_key". They never reach `payload_equal`.
  - The natural-key measure is a separate pure module with no coverage or LCM import.
- **Fourth list known everywhere.** `unlisted_source_classes` (run_fullcopy_sweep.py:566-567), `unlisted_classes_message` (555) and the `CLASS_NOT_ON_FLOOR` loop (coverage.py:890-893) all subtract the template list. `debug/fullsweep/census.py` has no floor-list awareness at all, so nothing to teach there.

## 2. Never-silently-equal: OK, with one sampling weakness (P2-1)
- **Divergence kinds.** All eight sub-kinds in `template_furniture.py` are emitted: EXTRA/MISSING_QUESTION, TEXT_DIVERGENT, ORDER_DIVERGENT, SOURCE_ONLY_WS, EXTRA_PERSON, PERSON_NAME_CHANGED, PERSON_MISSING_IN_SOURCE. `_template_block` rejects unknown sub-kinds as NOT-EVALUATED (coverage.py:952-954).
- **Source-only ws.** Computed per (domain, field) as `s_ws - t_ws` before pairing (lines 283-293). It is emitted as its own item and kept out of the text-divergence kinds. It lowers `reports_clean` because it adds an item.
- **Check did not run / errored / not supplied.** `measure_template_classes` maps each to `{"ran": False}`, and `_template_block` maps it to NOT-EVALUATED. `template_furniture_clean` requires `NATURAL_KEY_MEASURED` and zero items, so `reports_clean` is False. `None` for the whole mapping and `None` for one class are both handled (coverage.py:913-914, 938-939).
- **One-sided domains.** They are reported with `domain_present_on`. A domain with zero questions is keyed, so "present with none" is not "absent" (extract line 450).
- **Duplicates.** `Counter` multisets are used; the equal-list check precedes the multiset check.
- **Normalisation.** strip + NFC, no casefold, empty == absent (`_normalised_alts`).
- **ORDER vs TEXT.** The order is count -> identical -> multiset-equal (ORDER) -> else TEXT, which matches ruling item 2. TEXT wins over a coexisting reorder.

## 3. FR-136 validator: OK
- coverage.py:358-382 raises on a missing class, an empty reason, a measure not in `MEASURES`, and a duplicate row.
- coverage.py:421-432 adds three template pairs (vs in_scope, vs not-measurable, vs present-unmeasured) to the existing two. Together that covers all four lists, one class one list.
- `known_absent_corpus_wide` stays in_scope-only (the `stray` check, lines 405-411).
- The list is optional on read, so an older floor still loads.

## 4. src/gramtrans/Lib/census.py (shared with 038): minimal and safe, OK
- **Change size.**
  - `REQUIRED_CLASS_COUNT` goes to 78 (line 338), with a history comment.
  - `load_coverage_floor` (459-478) gains an overlap check. It raises `CoverageIncomplete(msg, both)`, which matches the `CensusFailure(message, classes)` signature and names the classes.
  - `NEVER_CREATED_CLASSES` is untouched (305-307).
  - Nothing was added to `class_list_provenance` or its emitters (810+). 038's `additionalProperties:false` is respected.
- **CP-1 derivation.** `DERIVATION_TABLES` is still `("TABLE 1","TABLE 2")`. `_iter_table_rows` matches `line.startswith("## " + heading)`. The new `## TABLE 5 -- TEMPLATE FURNITURE...` heading does not prefix-match "## TABLE 1" or "## TABLE 2", and `## TABLE 3`/`## TABLE 4` already coexisted the same way. The rows CmPerson/CmDomainQ now sit under TABLE 5 only, so the derived set is 78. A test (`test_inventory_template_section_is_not_a_derivation_table`) pins this.
- 78 + 0 additions is still consistent with `CENSUS_ADDITIONS = ()`.

## 5. Atomicity
- The file set named in the task (coverage-floor.json, census.py, object-inventory.md, tests, class-category-map.json, negative-controls.json) is mutually consistent at HEAD. The 80 -> 78 count appears in the floor, census.py, inventory and pins, and no stale 80-class pin turned up in my greps.
- Whether it is ONE commit (abb5d53) and green on its own: **UNVERIFIED** (no git/pytest access). The programmer reports 6517 passed, `-k 038` 1199 passed, and a before-pin-update run with 8 expected failures all fixed in the commit.
- Request: whoever merges should confirm `git show --stat abb5d53` lists all of those files, and that a checkout of abb5d53 alone passes the unit gate.

## 6. Negative controls: structurally plausible, hash correspondence UNVERIFIED
- negative-controls.json has 19 entries. Exactly four contiguous entries (lines 65/73/81/89) carry one new hash, `sha256:669b1e42...`. The other 15 share `sha256:6de6bde4...`. That is the shape expected if only `fieldplane.py` changed among the hashed modules, and it matches the programmer's account.
- I cannot recompute sha256 or run the recorder here, so I cannot confirm 669b1e42 matches the committed fieldplane.py.
- Request: run `python debug/run_fullcopy_sweep.py negative-controls` on HEAD and confirm a clean `git diff` on that file. A unit test on controls freshness exists, and the programmer reports it passing.

## 7. FieldReader.read_fields and the fieldplane hook: OK
- **`read_fields`** (field_reader.py:680-708):
  - It is read-only, using the same `_read` as `read_object` over a named subset.
  - An unknown or derived field raises `FieldReaderError`; it is never returned as an absent value.
  - Underlying failures are re-raised with class/field/guid context.
  - It increments `reads`.
  - No change to existing readers.
- **Hook** (fieldplane.py:1598-1615):
  - It uses the same open as the field plane. `objects_by_class` is the full enumeration, not narrowed by `classes`, so the template classes are present regardless of the caller's class filter or the object cap.
  - Failures become per-class `__error__` and are counted in `template_furniture_errors`.
  - A reader without `read_fields` yields errors for both classes (NOT-EVALUATED), never empty-and-equal.
  - `field_reads` is captured before the template reads, so the existing cost figure is unchanged.

## 8. Test quality: good
Covered: identical, extra question, missing question, changed text, reorder, text+reorder, duplicates, source-only ws (separately counted), target-only ws, disjoint ws, normalisation, one-sided domain, zero-question domain, Example fields, bounded sample, extra person, name change, no-shared-ws name, stock-missing, case-insensitive guid, validator negatives (two lists, bad measure, empty reason, duplicate, missing class), known_absent in_scope-only, not-supplied / errored / zero-comparison NOT-EVALUATED, report-only (grep that no verdict reads `reports_clean`), census pin 78 and overlap rejection, 038 provenance gained no key, driver predicate and unlisted message, gather hook and reader-without-read_fields.
Gaps are listed under P3.

## 9. Rulings on the programmer's open questions
1. **Zero comparisons -> NOT-EVALUATED:** acceptable. This is the FR-137 shape. A source with no domains cannot show equality, and the stock CmPerson makes the person case non-empty in practice. P3: document it in artifact-schema.md as intentional (the programmer says it is documented).
2. **Per-field SOURCE_ONLY_WS across ExampleWords/ExampleSentences:** acceptable and in the ruling's spirit ("never equal"). The programmer confirmed via `schema("CmDomainQ")` that all three fields are text, and the ruling said to compare ExampleWords only if it is a multistring. ExampleSentences turned out to be MultiString, not a sequence, so "count" does not apply. Keep per-field, but the artifact must make clear that the Question-only figures (7,933/5,929/4,384) are a subset of the per-ws totals. Already in the item `field` key; P3: also surface a per-field breakdown in `source_only_ws_alternatives`.
3. **`claim_counts` / `all_compared`:** acceptable. Template classes appear in neither claim count, and `all_compared` requires each to be NATURAL_KEY_MEASURED, so a NOT-EVALUATED template class cannot hide behind "compared". P3: `all_compared` stays True when a template class is measured with divergences (reports_clean is False then). A reader seeing `coverage_claim: compared` next to `reports_clean: false` might be confused; consider requiring `template_furniture_clean` for the compared wording or add one line to the schema doc.
4. **No side file, 25-item sample:** acceptable deviation. It avoids touching the T074 artifact path. But see P2-1, because the sample ordering makes the bounded sample much weaker than the ruling's intent. File the full-list side file as a T074-or-later follow-up.
5. **Pinned stock person GUID:** acceptable (one measured Default User GUID). P3: a template-version bump that changes it would flip PERSON_MISSING_IN_SOURCE to silence; add a note in the constant's comment or a test that the measured GUID is the one in the cycle-18 evidence.
6. **Name change on any shared ws:** acceptable and stricter than the ruling's "Name and primary-ws form only". Strictness lowers `reports_clean` more often, never hides a change. Keep.

## 10. Driver hunks: minimal
Hunks seen at HEAD are the import (line 100), the tuple entry (523), the set term (567), the message text (555) and the `template_furniture_results=` argument (837-840). All are outside T074's ranges (~500-560 excluded: 519-546 is only touched by the one tuple entry at 522-523; 1133, 1178-1185, 1360 and the artifact path untouched). Without a diff I cannot rule out other changes in the file. Confirm the file diff has only these five hunks (UNVERIFIED).

## Findings

**P2-1: the bounded sample is dominated by SOURCE_ONLY_WS and can bury ORDER/TEXT divergences.**
- Where: template_furniture.py:194-207 (`TemplateResult.as_dict`, `self.items[: self.sample_limit]`) with items appended per domain in sorted domain order (lines 257-323).
- Failure scenario: Mini (fr/es/zh-CN) against en-only Target emits SOURCE_ONLY_WS items for most of the 1,785 domains, so the first 25 items are all SOURCE_ONLY_WS. A real ORDER_DIVERGENT or TEXT_DIVERGENT in domain #1,500 is counted in `counts_by_kind` but has NO sample at all. The ruling item 6 and T073 say the exclusion "cannot hide" the #305 order defect. The count survives, but an operator has no pointer to the offending domain, and the full list is not published (no side file).
- Fix: sample per kind (for example first N per kind, kind order from `SUB_KINDS`), or sample non-SOURCE_ONLY_WS kinds first. Add one test with 30+ SOURCE_ONLY_WS items followed by one ORDER_DIVERGENT and assert the ORDER item is in `sample`.

**P2-2: `domains_clean` and the vacuous-ws path overstate "clean" for a domain with no shared text.**
- Where: template_furniture.py:312-314 and 284-287.
- Failure scenario: source has Question text only in `en`, target's paired domain has `en` empty and text in `fr` only. Shared ws is empty, so every key is `()` and counts match, so the domain is counted in `stats.domains_clean` and no TEXT item is emitted. The source `en` text is reported as SOURCE_ONLY_WS (so `reports_clean` is still False), and the target-only `fr` is counted in `target_only_ws_domain_fields`. So the never-silently-clean invariant holds, but `domains_clean` reads clean for a domain where nothing was compared.
- Fix: do not increment `domains_clean` when any compared field was vacuous (source text present, no shared ws). Optionally add `domains_vacuous` to stats. Add a test for this domain shape. The rule is already described in the module's blind-spot docstring; this is only a stat accuracy fix.

**P3-1: hand-supplied result dicts are trusted.** coverage.py:945-964 takes `counts_by_kind` as given; it does not cross-check `authored_not_carried` or the sample. A caller passing `ran: True, comparisons_performed: 1, counts_by_kind: {}` reads clean. Only `measure_template_classes` builds these in production, so this is low risk. A one-line consistency check (sum of counts equals `authored_not_carried` when present) would close it.

**P3-2: domain GUID case.** `measure_domain_questions` does not lowercase domain keys; the live extractor does (`str(dom).lower()`), as `measure_persons` does for persons. A hermetic caller mixing cases would see a spurious one-sided-domain item (loud, not silent). Normalise in the measure for symmetry with persons.

**P3-3: CmPerson-only edge.** With zero source persons and no stock target person, `comparisons == 0` -> NOT-EVALUATED. Correct under ruling, but the not-evaluated reason string says only "zero comparisons". Name the class and the two person counts for the reader.

**P3-4: claim_counts sum.** The two `claim_counts` keys no longer sum to the class total plus template classes. If artifact-schema.md or a validator asserts that sum, check it; I found no such assertion in the code I read.

**P3-5: tests missing for ruling edge cases.** (a) A mixed-case domain GUID. (b) The P2-1 sampling scenario. (c) A source-only ws on only one field (e.g. ExampleWords) asserting the per-field item `field` is set. (d) `all_compared` is False when one template class is NOT-EVALUATED. I did not find this directly asserted by name, though `test_template_classes_are_in_no_claim_count_and_block_all_compared` appears to cover (d).

**P3-6: integration snapshots.** The recorded 038 snapshots (`census-038-*.json`, `before-after-038-*.json`, `two-mode-038-ngoreme.json`) carry CmDomainQ/CmPerson rows and the old provenance hashes. The programmer listed them honestly. They assert against the recorded files, so they do not fail today, but a re-record will drop two rows. Add a follow-up note so the next re-record is deliberate.

## Final assessment
Overall: 91/100. APPROVE. The contract conflict is resolved cleanly and the never-silently-clean invariant holds on every path I could trace. Census.py is a minimal, safe change to a file shared with 038. The recommended follow-ups before the live Mini -> Target run are P2-1 (sample per kind) and P2-2 (vacuous domains not counted clean). Neither blocks T073.

Reviewer note on verification: I could not run git or pytest, so items 5, 6 and 10 are static-only. Before ticking T073, someone with a shell should confirm (a) `git show --stat abb5d53` carries the whole file set, (b) the unit gate is green at abb5d53 alone, (c) negative-controls hashes match a fresh `negative-controls` recorder run, and (d) the run_fullcopy_sweep.py diff has only the five hunks above.

Files read: debug/fullsweep/template_furniture.py, debug/fullsweep/coverage.py, debug/fullsweep/fieldplane.py, debug/fullsweep/field_reader.py, debug/run_fullcopy_sweep.py, src/gramtrans/Lib/census.py, specs/035-fullsweep-fidelity/contracts/coverage-floor.json, specs/035-fullsweep-fidelity/contracts/negative-controls.json, specs/035-fullsweep-fidelity/object-inventory.md, specs/035-fullsweep-fidelity/tasks.md (T073), reviews/cycle24-domain.md, reviews/cycle24-programmer-t073.md, tests/unit/test_035_t073_template_furniture.py (test names).

Reviewed By: QC Agent (lex-qc)
