# Cycle 24 -- synthesis and merge report, T073 (CmDomainQ / CmPerson census scope)

Branch `035-t073-census-scope` (cut from main `0187cca`). Not pushed, not merged.
Crew this cycle: lex-domain (cycle24-domain.md), lex-programmer
(cycle24-programmer-t073.md), lex-qc (cycle24-qc.md), lex-verification
(cycle24-verification.md); QC fix round and this synthesis by the main session.

## The contract conflict and the choice: OPTION (a)

`excluded_present_unmeasured` means LISTED AND NOT COMPARED (R7, cycle-13 ruling).
The cycle-17 ruling attached comparison guards to these two classes, and those two
meanings cannot both hold. **Chosen: (a), a new floor disposition,
`excluded_template_furniture_natural_key`**, with status token `NATURAL_KEY_MEASURED`.
lex-domain ruled it in cycle 24, item 1.

Why (a) and not (b):
* Under (b), the coverage block would report "present-unmeasured, never clean" for
  a class that a separate guard did compare. That contradicts itself and hides that
  the guard ran. It is the "excluded_present_unmeasured with guard" label that T073
  forbids, reached by another route.
* Under (b), an "OUT but compared" side channel sits next to the R7 path that
  `_require_in_scope` protects. That is a drift risk. A separate list keeps R7
  exactly as it was for the 79 OUT classes.
* Only (a) lets a clean natural-key match be reported as measured. Equally, only (a)
  lets a check that did not run be reported as NOT-EVALUATED rather than as
  "unmeasured by design".

The cycle-17 text is NOT the authority for the label. It proposed the forbidden
form. cycle24-domain.md supersedes it.

## What landed (atomic work commit `abb5d53`; QC fixes `699e0d2`)

* `coverage-floor.json`: CmDomainQ and CmPerson move from `in_scope_classes` (80 -> 78)
  to the new list. CmDomainQ is measured `per_owner_ordered_natural_key` (owner
  CmSemanticDomain.Questions); CmPerson is measured `guid_subset`.
* `object-inventory.md`: the two rows move from TABLE 2 to `## TABLE 5 -- TEMPLATE
  FURNITURE` (advisory, not a derivation input; the heading does not prefix-match
  TABLE 1/2).
* `src/gramtrans/Lib/census.py` (shared with 038): `REQUIRED_CLASS_COUNT` 80 -> 78.
  A load-time check raises `CoverageIncomplete` for a template class that is also in
  scope or not-measurable. `NEVER_CREATED_CLASSES` is untouched (lex-domain: wrong
  label). No provenance key was added, because 038's schema is
  `additionalProperties: false`. Ruling item 7's "advisory row kept" is implemented
  as the advisory INVENTORY section, not as a 038 census row: a row would need a new
  `in_class_list_via` enum value in 038's schema, which 035 does not own.
* `debug/fullsweep/coverage.py` (FR-136 validator and readers):
  * The validator enforces one class, one list, across all four lists, and checks
    the measure and reason.
  * The report gains a `template_furniture` block.
  * A template class whose check did not run, errored, or made zero comparisons is
    NOT-EVALUATED.
  * Any AUTHORED_NOT_CARRIED item lowers `reports_clean`.
* NEW `debug/fullsweep/template_furniture.py`: pure measures per ruling items 2 and 5,
  plus an extraction adapter. The adapter runs in the SAME read-only open as the
  field plane, through the new `FieldReader.read_fields`.
* `debug/run_fullcopy_sweep.py`: five small hunks (out_of_scope predicate, unlisted
  set and message, `template_furniture_results` passed to `classify_coverage`), all
  clear of T074's ranges.
* `class-category-map.json`: the two entries are removed (the map must equal
  in_scope).
* `expected-divergent.json`: unchanged. Nothing rejects roster rows for an
  out-of-scope class.
* Docs: artifact-schema.md, data-model.md, quickstart.md.
* `negative-controls.json`: re-recorded by the repo recorder. Only the 4 FIELD-PLANE
  hashes moved (fieldplane.py); the QC fix round moved none.

## Verdict effect (ruling item 4)

Divergences are reported as AUTHORED_NOT_CARRIED sub-kinds: EXTRA_QUESTION,
MISSING_QUESTION, TEXT_DIVERGENT, ORDER_DIVERGENT, SOURCE_ONLY_WS, EXTRA_PERSON,
PERSON_NAME_CHANGED, PERSON_MISSING_IN_SOURCE. They are REPORT-ONLY. They lower
`reports_clean` and create no failing verdict. Today nothing on the project path turns
`reports_clean` into a verdict, and a test pins that. Any such wiring is T074-or-later
work, not invented here. ORDER_DIVERGENT stays a distinct sub-kind, so this exclusion
cannot hide #305's order defect. Source-only fr/es/zh-CN alternatives are
SOURCE_ONLY_WS. They are counted separately, never read as equal, and not asserted to
be #305 loss (ruling item 3).

## Acceptance (tasks.md T073)

| Item | Status |
|---|---|
| Conflict resolved deliberately, choice and reason recorded | MET: option (a), this document and cycle24-domain.md; the coverage-floor `_source` carries a dated T073 line |
| coverage-floor, census.py, object-inventory.md land together | MET: one commit `abb5d53`, green on its own (verification A3: 2683 passed at abb5d53 alone, -k "035 or 038") |
| Census and coverage tests pinned to the new counts | MET: 78 required; 80 rows by design (78 + MoForm/MoMorphSynAnalysis) |
| Hermetic: authored extra question / changed text / reordered questions reported, not silently equal | MET (plus text+reorder, duplicates, one-sided domain, source-only ws, normalisation) |
| Hermetic: extra CmPerson reported as authored | MET (EXTRA_PERSON; also PERSON_NAME_CHANGED) |
| Order checked so the exclusion cannot hide #305's Questions order defect | MET: ORDER_DIVERGENT distinct; sample is per kind (QC P2-1) |
| 038 census tests still pass | MET: `-k 038` 1199 passed |
| Negative controls re-recorded if hashes moved | MET (FIELD-PLANE x4; verified current by the freshness test) |

## QC (cycle24-qc.md): APPROVE 91/100, no P0/P1

* P2-1 (sample dominated by SOURCE_ONLY_WS): FIXED in `699e0d2`. The sample now holds
  up to `sample_limit` items of each sub-kind, with a test.
* P2-2 (vacuous domain counted clean): NO CHANGE NEEDED. A vacuous domain (source
  text, no shared ws) always emits SOURCE_ONLY_WS, so `domains_clean` cannot count
  it; an assert now pins this.
* P3-2 (domain GUID case): FIXED. Keys are lowered and collisions raise.
* QC's four UNVERIFIED requests (commit file set, abb5d53 green alone, controls
  current, driver has only five hunks): all confirmed, by verification A3/A4 and by
  the main session (`git diff --stat`: 5 hunks, +12/-4).
* Left open (P3, recorded): P3-1 hand-supplied result dicts are trusted; P3-3 the
  NOT-EVALUATED reason text for CmPerson; P3-4 claim_counts sum; P3-5 (c) a test
  for a source-only ws on one field only; P3-6 the 038 integration snapshots, whose
  next re-record will drop two rows and must be deliberate. Plus the
  `coverage_claim: compared` next to `reports_clean: false` wording (QC section 9.3).

## Verification (cycle24-verification.md): A PASS, B PASS, C NOT VERIFIED

* Read-only, Ejagham Mini: 7,938 questions over 1,792 domains, 1 person. Question ws
  counts are en 7938, fr 7933, es 5929, zh-CN 4384, matching cycle 18. Mini vs Mini:
  0 items.
* Read-only, Mbugwe LizzieHC practice vs Mini (a measurement, not a transfer):
  * EXTRA_PERSON 5 and PERSON_NAME_CHANGED 1 (the stock GUID renamed "Emmanuel Shishe").
  * TEXT_DIVERGENT 1008 domains (en template text differs between the two projects).
  * SOURCE_ONLY_WS (swh). Every divergence was reported.
* Domain count note: 1,792 domains enumerated (cycle 18 quoted the 1,785 that own
  questions).

## NOT VERIFIED (needs a Target write; not run because T074/T075 may be using Target)

The end-to-end Ejagham Mini -> freshly restored Target sweep. Run it when nothing
else is using Target, with `PYTHONPATH=src` so the branch's `census.py` is imported:
the editable install points at the main checkout.

```
python -c "import sys; sys.path.insert(0,'.'); from tests.integration.harness.restore import restore_target; restore_target('Target', r'backups/Target 2026-07-06 0218.fwbackup')"
python debug/run_fullcopy_sweep.py project --source "Ejagham Mini" --target Target --backup "backups/Target 2026-07-06 0218.fwbackup" --baseline-sha256 41bc18b3f1580f147d5788022d9e625068349f486cd0831eda038720f8bf0995 --intent baseline --exclude-categories "" --diagnostic-level normal
```

Expected `coverage.template_furniture`:
* CmDomainQ: NATURAL_KEY_MEASURED, about 1,792 comparisons, no count, order or text
  items, and SOURCE_ONLY_WS fr/es/zh-CN.
* CmPerson: NATURAL_KEY_MEASURED with 0 items.
* `reports_clean` False.

Anything else is a finding. In particular, an en TEXT_DIVERGENT would contradict
cycle 18.

## Open items handed on

* The cycle-15 pilot's 1,785 "both-differ" CmSemanticDomain.Questions order finding
  is NOT resolved by T073 (ruling item 6). It stays with #305 or the field-plane
  owner.
* A full-list side file for template items is a T074-or-later follow-up. The
  artifact carries counts plus a per-kind sample.
* The 038 integration snapshots (`census-038-*`, `before-after-038-*`,
  `two-mode-038-ngoreme.json`) still carry CmDomainQ/CmPerson rows and old floor
  hashes. Their next re-record drops two rows and must be deliberate.
* Commit trailer: `abb5d53`/`cc6492b` carry a "Claude Sonnet 5.5" co-author line,
  added by the subagent's harness. Cosmetic.

## Gates

`pytest tests/unit -m "not integration and not requires_live_project"`:
* main baseline: 6457 passed, 74 skipped, 6 deselected, 13 xfailed, 0 failed.
* branch HEAD: 6519 passed, 74 skipped, 6 deselected, 13 xfailed, 0 failed (+62 new
  tests, no new FAILED/ERROR IDs).

`-k 038`: 1199 passed.

## Verdict

T073 acceptance met; QC has no open P1. Ready to merge (not merged, per instruction).
The live Mini -> Target confirmation above is outstanding and is not an acceptance
item.
