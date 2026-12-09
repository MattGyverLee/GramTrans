# Cycle 24 -- programmer report, T073 (CmDomainQ / CmPerson census scope)

Branch `035-t073-census-scope`, cut from main `0187cca`. Work commit `abb5d53`
(code, contracts, inventory, tests and re-recorded controls together, so the commit
is green on its own); this report is the commit after it. Not pushed, not merged,
T073 not ticked in tasks.md, no GitHub issue touched. FLExToolsMCP was
DISCONNECTED this session; every LCM fact below was read through the repo's own
`FieldReader` / `open_project_readonly` on `Ejagham Mini` (read-only, one fresh
process per probe), never from memory. `Target` was not opened. No transfer or
write of any FieldWorks project was run.

## What changed

| File | Change |
|---|---|
| `contracts/coverage-floor.json` | `CmDomainQ`, `CmPerson` removed from `in_scope_classes` (80 -> 78). New list `excluded_template_furniture_natural_key` (rows `class`, `measure`, `reason`; CmDomainQ also `owner_class` CmSemanticDomain, `owning_field` Questions). Reasons are the cycle24-domain.md item 1 texts verbatim. `_source` gets a dated T073 sentence. `schema_version` stays 1. |
| `debug/fullsweep/template_furniture.py` (new) | Pure measures (`measure_domain_questions`, `measure_persons`), `TemplateResult`, `measure_template_classes`, and the thin live adapter (`extract_template_inputs`). No LCM import. |
| `debug/fullsweep/coverage.py` | `TemplateFurniture`, `CoverageFloor.template_furniture` (after `path`), FR-136 validation, `classify_coverage(template_furniture_results=)`, `_template_block`, `CoverageReport.template_furniture`, `template_furniture_clean`, `status_for`, `as_dict` block, `STATUS_NATURAL_KEY_MEASURED`. |
| `debug/fullsweep/fieldplane.py` | `FieldPlaneSide.template_furniture` / `template_furniture_stats`; `gather_field_plane_side` calls the extraction in the SAME open, after the owner index; own cost keys `template_furniture_reads`, `template_furniture_errors`. `field_reads` is unchanged (it excludes the template reads). |
| `debug/fullsweep/field_reader.py` | `FieldReader.read_fields(cls, guid, names)`: named-field subset of `read_object`. |
| `debug/run_fullcopy_sweep.py` | Four small hunks: import; one tuple entry in `out_of_scope_predicate`; one set term in `unlisted_source_classes`; message names the fourth list; `template_furniture_results=` into `classify_coverage` in `record_plane_2_measurements` (around line 829, outside T074's ranges). |
| `src/gramtrans/Lib/census.py` | `REQUIRED_CLASS_COUNT` 80 -> 78 with the history comment citing T073 and cycle24-domain.md. `load_coverage_floor` raises `CoverageIncomplete` (naming the class) when a template-list class is also in `in_scope_classes` or `excluded_not_measurable`. `NEVER_CREATED_CLASSES` untouched. No new `class_list_provenance` key. |
| `object-inventory.md` | CmPerson / CmDomainQ rows leave TABLE 2 for a new `## TABLE 5 -- TEMPLATE FURNITURE, NATURAL-KEY MEASURED (advisory, not a derivation input)`. TABLE 2 distinct count 26 -> 24; Counts section amended. |
| `contracts/class-category-map.json` | The two class entries removed (the loader test requires map classes == in_scope). The `owned-only-never-created` reason token stays defined, with a note that no class uses it now. |
| `contracts/negative-controls.json` | Re-recorded (below). |
| `contracts/artifact-schema.md`, `data-model.md`, `quickstart.md` | `coverage.template_furniture` block; CoverageFloor roster 78 and the fourth list; the Unlisted-class HarnessError names four lists. |
| tests | New `tests/unit/test_035_t073_template_furniture.py` (60 tests). Pin updates in `test_035_t045h_floor_and_class_list.py`, `test_035_t045i_field_reader.py`, `test_035_class_category_map.py`, each with a T073 rationale. |

## Option (a), and why

Chosen over (b) per cycle24-domain.md item 1. `excluded_present_unmeasured` has an
enforced meaning (listed, NOT compared, never clean); putting a class that a guard
DID compare under it reads "present-unmeasured" while the guard ran, which hides
the measurement. (b) leaves the class in the OUT category and adds a side channel
of "OUT but compared", which drifts toward the plane-1 path R7's
`_require_in_scope` exists to keep closed. A separate disposition removes both.
The new list is NOT labelled "excluded_present_unmeasured with guard".

## Design as built

**Floor + validator.** `load_coverage_floor` requires a non-empty class and reason,
a `measure` in `template_furniture.MEASURES`, no duplicate, and now rejects a class
on any two of the FOUR lists. `known_absent_corpus_wide` stays in_scope-only. The
list is optional on read (absent = empty), so an older floor still loads.

**CmDomainQ measure** (cycle24-domain.md item 2 as written). Pairing by owning
domain GUID, never a question GUID. Shared writing systems are computed per
(domain, field) BEFORE any pairing; text is stripped + NFC, not case-folded; empty
== absent; key = tuple of `(field, ws, text)` over shared ws in sorted order,
fields in fixed order; multisets. Classification order: count differs ->
EXTRA/MISSING_QUESTION; identical -> clean; same multiset -> ORDER_DIVERGENT; else
TEXT_DIVERGENT (wins over a coexisting reorder). Direction: EXTRA = source has
more. Fields compared: see Interpretation 1.

**SOURCE_ONLY_WS.** One item per (domain, field, ws) where the source has a
non-empty alternative and the target's paired domain has none, `count` = source
questions carrying it. `source_only_ws_alternatives` sums per ws. Never counted as
text divergence, never read as equal, lowers `reports_clean`, no verdict.

**CmPerson.** EXTRA_PERSON per source GUID missing in target; PERSON_NAME_CHANGED
on a shared GUID whose Name differs on a shared ws (or shares no ws); 
PERSON_MISSING_IN_SOURCE for a target person in `STOCK_PERSON_GUIDS`
(`5d543e4f-50d7-41fe-93a7-cf851c1d229e`, "Default User") absent from the source.
Other target-only persons are a stat, not an item. No notebook walk.

**Coverage.** Each template class gets a block: `NATURAL_KEY_MEASURED` with counts
by sub-kind, comparisons performed, `source_only_ws_alternatives`, stats and a
25-item bounded sample; or `NOT-EVALUATED` with `not_evaluated_reason` when the
check was not supplied, errored, was malformed, or performed ZERO comparisons.
`reports_clean` additionally requires every template class measured with zero
items. `status_for` knows them. The `CLASS_NOT_ON_FLOOR` contradiction loop
subtracts the list. `claim_counts` keeps its two keys and counts the template
classes in neither (a measured one is not "listed, not compared" nor compared in
the GUID/field sense); `all_compared` additionally requires every template class
measured. Both choices are documented in `as_dict` and `artifact-schema.md`.

**Report-only.** `reports_clean` is read by nothing outside `coverage.py` (a test
greps `debug/` and `src/`); no verdict, exit code or guard reads it, and none was
added (item 4). Wiring AUTHORED_NOT_CARRIED into a verdict is T074 or later.

**Live adapter.** Same project open as the field plane. Questions are taken in each
`CmSemanticDomain.Questions` sequence order (sequence index, never `OwnOrd`); every
domain is keyed even with zero questions, so "domain present, no questions" is not
"domain absent". `questions_unreached` (CmDomainQ not reached via any domain) is
published, not zeroed. Any failure becomes a per-class `__error__` and the class
reads NOT-EVALUATED; the gather still completes. A reader without `read_fields`
(a hand-built fake) yields errors, never an empty-and-equal class.

## Interpretations and additions to confirm

1. **Fields.** `FieldReader.schema("CmDomainQ")` on Ejagham Mini read:
   `Question` MultiUnicode, `ExampleWords` MultiUnicode, `ExampleSentences`
   MultiString (plus base fields). All three are text, so all three are compared;
   `ExampleSentences` is NOT a sequence, so "count and shared-ws text" does not
   apply. Live self-extraction counts: Question en 7938 / es 5929 / fr 7933 /
   zh-CN 4384 (equal to the ruling's measured figures), ExampleWords and
   ExampleSentences also carry fr/es/zh-CN, so SOURCE_ONLY_WS on Mini will include
   those fields; the per-field detail is in each item.
2. **One-sided domain.** No ninth kind: its questions are EXTRA (source only) or
   MISSING (target only) with `domain_present_on`. A one-sided domain with zero
   questions yields no item (plane 1 measures CmSemanticDomain identity).
3. **"Stock" person** is pinned to the one measured Default User GUID.
4. **PERSON_NAME_CHANGED "primary ws"** is read as: differs on any shared ws, or no
   shared ws at all (cannot be shown equal). Both-empty is equal.
5. **Zero comparisons => NOT-EVALUATED.** A class measured over nothing is not
   NATURAL_KEY_MEASURED (the FR-137 shape).
6. **Target-only ws** is not reported (the ruling asks for source-only); counted in
   `stats.target_only_ws_domain_fields`. A domain-field with source text but NO
   shared ws is counted in `stats.vacuous_text_domain_fields` and its source text
   surfaces as SOURCE_ONLY_WS.
7. **item 7 "advisory row kept"** is the advisory inventory section only, no 038
   census row (as recorded by the main session). No 038 contract file was edited
   and no provenance key added (`classListProvenance` is additionalProperties
   false).
8. **No side file** for the full divergence list (item 2): it would touch the
   artifact-path code T074 is editing. The full list stays on
   `TemplateResult.items`; the artifact carries counts and a bounded sample.
   Deviation for QC.
9. **expected-divergent.json untouched.** Its CmDomainQ/CmPerson rows are retained:
   `census.py`/`fieldplane.py` do not reject roster rows for out-of-scope classes,
   `test_035_compare.py`'s `CONTRACT_CLASS_COUNT = 97` already counts classes
   outside the in-scope set (its comment says the originals are retained), and
   `test_035_t045i_field_reader.py` still pins `CmPerson` time fields via
   `is_roster_excluded`. Only the "all 80 in-scope" test became 78.
10. **Trailer.** The brief asked for "Claude Opus 5.5"; the commits carry
    "Claude Sonnet 5.5", the model that actually wrote them (the harness's
    attribution rule).

## Residual risks

- **Cycle-15 `CmSemanticDomain.Questions` "both-differ" order finding is NOT
  resolved** (item 6). Plane 1 is unchanged; the finding stays open with #305 or
  the field-plane owner. A clean natural-key ORDER result would support, not retire,
  it.
- The CmDomainQ pairing carries a 1,792-domain input per side in memory
  (~8k small dicts); measured extraction on Mini is 6.6 s and 25,607 reads. Not an
  issue, but the Target side is not measured.
- Two classes now go through a code path in `gather_field_plane_side` that older
  tests' fake readers lack; handled as recorded errors, but a future reader
  without `read_fields` makes both classes permanently NOT-EVALUATED on the live
  path.
- `SOURCE_ONLY_WS` will fire on essentially any richer-template source (by design,
  report-only). Reading `reports_clean` False on every Mini run is expected until a
  template-version decision is made.

## NOT verified live

The Mini -> pristine Target natural-key comparison needs a Target read, which was
forbidden this session. What WAS run live (read-only, Mini only): the schema read,
the extraction (7,938 questions reached, 0 unreached, 1 person, 0 errors) and a
self-vs-self measure (1,792 domains clean, 0 items). Run later, with `Target`
freshly restored by `tests/integration/harness/restore.py` and nothing else using
it:

```
python debug/run_fullcopy_sweep.py project --source "Ejagham Mini" --target Target     --intent baseline --exclude-categories "" --diagnostic-level normal     --backup "backups/Target 2026-07-06 0218.fwbackup"
```

(flags from `project --help`; confirm the required `--exclude-categories` value and
the restore step with whoever owns the live run; this WRITES Target) and read
`coverage.template_furniture` in the artifact. Expected from cycle 18: CmPerson
measured with 0 items; CmDomainQ measured, 0 count/order/text items on `en`, and
SOURCE_ONLY_WS items for fr, es, zh-CN (Question 7,933 / 5,929 / 4,384 plus the
Example fields).

## Gates

- Unit gate (`-m "not integration and not requires_live_project"`):
  **6517 passed, 74 skipped, 6 deselected, 13 xfailed, 0 failed**.
  Baseline on unmodified main: 6457 passed, same skips/deselects/xfails, 0 failed;
  6517 = 6457 + 60 new tests. Diff of FAILED/ERROR IDs against the baseline: none
  new (the baseline has none).
- `-k 038`: **1199 passed**, 5411 deselected, 0 failed.
- First run before the pin updates: 8 failed (class-category-map pin, controls
  freshness, three t045h pins, the 80-class t045i pin, the exact-one-list pin,
  the 80-count derivation test), all expected and all fixed in the commit.

## Negative controls

Re-recorded with `python debug/run_fullcopy_sweep.py negative-controls` (offline,
hand-built contexts, no project): 19 guards, all "ok ... (fail)". Only
`fieldplane.py` moved among the hashed modules: the 4 FIELD-PLANE
`guard_module_hash` lines changed (`sha256:148bfdb4...` -> `sha256:669b1e42...`; the
modules hashed together) plus every `recorded_at` restamp. The 15 object-plane
hashes did not move. No hash was hand-edited. `field_reader.py`, `coverage.py` and
`template_furniture.py` are not hashed.

## Integration-only files that will diff / need a look (not fixed)

None of these runs in the unit gate; none was run.

- `tests/integration/_snapshots/census-038-*.json`, `before-after-038-*.json`,
  `two-mode-038-ngoreme.json`: recorded 038 artifacts that carry `CmDomainQ` /
  `CmPerson` rows and 82-row class lists with the old inventory/floor SHA-256 in
  `class_list_provenance`. They assert against the RECORDED snapshot, so they do not
  break today; a re-record against the new census will have 80 rows and no
  CmDomainQ / CmPerson row.
- `tests/integration/test_object_census.py` around line 2200 (`STARTER_HIERARCHY`,
  `OWN_OBJECTS` with `CmPerson`): LCM inheritance arithmetic, independent of the
  floor; expected unaffected. Lines ~3769 and any live assertion that derives the
  class list through `derive_class_list` will see 78 required / 80 rows.
- A live 038 census run (`required_class_count` 82 -> 80) will no longer emit a row
  for the two classes; any live test pinning 82 will need the same T073 re-pin.

## For QC

1. Is zero-comparisons => NOT-EVALUATED (Interpretation 5) acceptable, given a
   source project with no questions would then read NOT-EVALUATED forever?
2. Per-field SOURCE_ONLY_WS (including ExampleWords / ExampleSentences) is wider
   than the ruling's quoted Question-only numbers; confirm that is intended.
3. `all_compared` / `claim_counts` handling of the template classes.
4. The side-file deviation (Interpretation 8).
5. `cycle24-domain.md` is still untracked in this worktree (the main session saved
   it); not committed here.
