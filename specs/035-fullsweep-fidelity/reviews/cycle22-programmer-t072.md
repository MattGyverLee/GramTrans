# Cycle 22 -- programmer report, T072 (identity-aware OwnerPlacement owner rule)

Branch `035-t072-ownerplacement`, cut from main `e3a8390`. Work commit `8e01e8d`
(code, tests, schema doc and the re-recorded controls together, so the commit is
green on its own); this report is the commit after it. Not pushed, not merged,
T072 not ticked in tasks.md. Offline only: no FieldWorks project was opened, no
integration or live test was run.

## What changed

| File | Change |
|---|---|
| `debug/fullsweep/identity.py` | New section "T072 -- OWNER IDENTITY": `resolve_owner_identity`, `OwnerIdentity`, the `OWNER_BASIS_*` vocabulary, `SINGLETON_OWNER_CLASSES = {"LangProject"}`, `OWNER_CHAIN_MAX_DEPTH = 64`, `OWNER_REFUSED_NO_REMAP_RECORD`. Pure; no LCM. |
| `debug/fullsweep/fieldplane.py` | Placement branch in `_compare_field` (new `owner_resolver` keyword); `FieldPlaneComparator` builds and memoizes the resolver and publishes `comparisons.owner_placement`; `FieldPlaneSide.owner_index`; `_build_owner_index` called from `gather_field_plane_side`; three `cost` keys. Comment at `KIND_BY_CELLAR_TYPE["DerivedPlacement"]` corrected. |
| `debug/fullsweep/field_reader.py` | `FieldReader.owner_structure(cls, guid)` (structural read for the index). Module docstring: the "OWNERPLACEMENT CAVEAT" is replaced by "HOW IT IS COMPARED (T072)" plus a narrowed "CAVEAT -- WHAT REMAINS". |
| `debug/run_fullcopy_sweep.py` | Comment only (5 lines) at `remap_record=None`. No wiring change was needed: the comparator takes the indexes from the `source_side` / `target_side` it is already given. |
| `specs/035-fullsweep-fidelity/contracts/artifact-schema.md` | Documents the new `comparisons.owner_placement` sub-block. Not on the expected-files list; added because the block is a contract shape. |
| `specs/035-fullsweep-fidelity/contracts/negative-controls.json` | Re-recorded by the repo's recorder (see below). |
| `tests/unit/test_035_t072_owner_placement.py` | New, 63 tests. |

`compare.py` is untouched. `src/`, `census.py`, `coverage-floor.json` and
`build_ws_mapping_for_mode` are untouched.

## Design as built

**A. Owner index.** `FieldPlaneSide.owner_index` is
`{guid: {"class", "owner", "field", "field_type"}}` for every object the project
enumerates. It is built THROUGH THE READER (`reader.owner_structure`), in the same
open, after the field census, from the `objects_by_class` that `_enumerate_objects`
already returns. It is not narrowed by `classes` and not capped by
`max_objects_per_class`. An object whose owner cannot be read is left out;
`cost["owner_index_unread"]` counts them and `cost["owner_index_unread_example"]`
keeps the first failure verbatim (`cost["owner_index_objects"]` is the index size).
R7 is argued in the `_build_owner_index` and `owner_structure` docstrings: only the
base `CmObject` owner (flid 103) and owning flid are read, plus metadata; no stored
payload field of any class is read, and no OUT class enters the census, the
comparator or a finding.

**B. The rule** (`identity.resolve_owner_identity`) is the seven rules in the order
ruled, returning a frozen `OwnerIdentity(same, basis, reason)` with `same` True /
False / None (refused). Bases: `identity`, `singleton`, `atomic-owning-chain`,
`natural-key`, `different-owner`, `unresolvable`, `refused`.

**C. Comparator.** `rule` stays `RULE_STRUCTURE`, subtype `SUB_CONTENT`; no new rule
token, no new distortion subtype. Owning field differs -> finding. Same owner ->
`EQUAL` with `detail={"owner_basis": ...}`. Refused -> `performed=False` with the
reason. Different / unresolvable -> `DISTORTED` with `owner_basis` and
`owner_reason`. The resolver is memoized per (source owner, target owner) pair, and
`resolve_owner_identity` keeps its own memo of every pair up the chain.
`comparisons_block()` gains `owner_placement`: `comparisons`, `by_basis`,
`distinct_owner_pairs`, `source_index_objects`, `target_index_objects`. No validator
rejects the extra key (I searched `artifact.py`, `guards.py`, `coverage.py` and the
035 tests for a closed key set on the comparisons block and found none).

## Deviations from the ruling, and additions

1. **`FieldPlaneSide.owner_index` defaults to `None`, not `{}`.** A side built by
   hand then says "no index was built" rather than "an empty project". Both resolve
   a differing owner GUID as unresolvable, so the outcome is the same; the gather
   always sets a dict.
2. **`owner_structure` does not go through `schema(cls)`**, unlike the existing
   `_placement`. `schema()` enumerates a class's payload fields and raises on a type
   outside the measured 16, which an OUT class may hold, so it would have made the
   owner of an unreadable class unindexable (and would have been a payload-metadata
   read of an OUT class). Instead the `OwningFlid` flid is the constant 104 (stated
   as measured in the module docstring), CHECKED once per reader against
   `mdc.GetFieldName(104) == "OwningFlid"`. If a real metadata cache disagrees the
   read raises, every object is counted unread, and every differing owner becomes an
   unresolvable finding. It fails loud, not silent. This is the one live assumption
   I could not verify (see "Not verified").
3. **A refusal carries `detail={"owner_basis": "refused"}`** so the per-basis count
   can see it. The ruling only specified `performed=False` with the reason.
4. **Three counting/finding values beyond `identity.OWNER_BASES`**, all in
   `fieldplane.py`: `owning-field-differs` and `placement-keys-differ` (findings
   decided without asking about the owner) and `unowned-on-a-side` (a counting
   bucket for pairs the null/shape rules decide first), so `by_basis` always sums to
   `comparisons`.
5. **`placement-keys-differ` is new behaviour I added.** The reader emits exactly
   `owner` and `field`; a placement carrying any other key that differs is a finding
   rather than being ignored. Before T072 the whole dict was compared, so ignoring
   extra keys would have been a silent narrowing.
6. **Cycle- or depth-derived answers are returned but not cached**, because they
   depend on where the walk started.
7. **GUID equality is checked before the index lookup and before the roster rule**
   (rule 1 first, as ruled). Consequence worth stating: a roster-class owner with an
   EQUAL GUID compares equal with no remap record (FR-186, identity is
   authoritative, the same as `classify_link`'s roster branch); only a roster-class
   owner whose GUID DIFFERS is refused.

## Behaviour change to expect on the live path

- Children of LangProject, of anything on an atomic chain below it (LexDb and the
  lists it owns atomically, as far as the metadata cache types those fields
  `OwningAtom`), and of an atomic slot under a GUID-equal owner now compare equal
  on `OwnerPlacement`.
- Children of a natural-key-roster owner whose GUID differs (the roster today:
  WfiWordform, ReversalIndex, ReversalIndexEntry, PhPhoneme, PhNCSegments,
  PhNCFeatures, PartOfSpeech, MoMorphType, LexEntryInflType) move from FINDING to
  REFUSED, because the driver passes `remap_record=None`. They are counted under
  `owner_placement.by_basis["refused"]` and in the class's `refusal_reasons`. An
  object whose only compared field was that placement becomes "never compared"
  (`payload_equal` -> None) instead of "compared unequal". Both fail
  TOTAL-ACCOUNTING, under different reasons.
- Children of an owner in a COLLECTION or SEQUENCE field whose GUID differs (for
  example a possibility under a non-GUID-preserved parent possibility) are still
  findings: nothing but a GUID or a natural key identifies a member of a collection.
  If the cycle-15 residue contains such cases they will remain.

## Red before, green after

- Behavioural red on an exported copy of baseline `e3a8390` (`git archive`, run
  outside the worktree): a LexEntry pair whose only difference is the LexDb owner
  GUID gives `payload_equal -> False` with a published `OwnerPlacement DISTORTED
  structure` finding. That is the false positive.
- Test-first red in the worktree: with only the `OWNER_BASIS_*` vocabulary present
  and no rule, `python -m pytest tests/unit/test_035_t072_owner_placement.py -q -p
  no:cacheprovider` -> **62 failed** (the file had 62 tests then; one counting test
  was added afterwards).
- Green: the same command -> **63 passed**.

## Gates

Baseline (lead's run, untouched `e3a8390`, both modes): 1 failed, 6391 passed, 74
skipped, 6 deselected, 13 xfailed; the failure is
`tests/unit/test_034_gate_default.py::test_default_gate_constructs_and_confirms_with_no_qapplication`.

Command in both modes:
`python -m pytest tests/unit -q -p no:cacheprovider -m "not integration and not requires_live_project"`

| Mode | Result | Failing set |
|---|---|---|
| Normal | 1 failed, 6454 passed, 74 skipped, 6 deselected, 13 xfailed | the one baseline failure, nothing else |
| `GRAMTRANS_PROJECTS_ROOT=C:\no-such-fieldworks-projects-root` (does not exist) | 1 failed, 6454 passed, 74 skipped, 6 deselected, 13 xfailed | the one baseline failure, nothing else |

6454 = 6391 + 63 new tests. The pre-existing 034 failure was not touched and not
added to known-failures.

## Negative controls

The pins moved: `fieldplane.py` is one of the two modules the four FIELD-PLANE
controls hash, so `test_every_recorded_control_is_current_against_its_own_modules`
went red (4 stale) after the change. Re-recorded with the repo's own procedure,
`python debug/run_fullcopy_sweep.py negative-controls`: 19 guards, every line
"ok ... (fail)", "[OK] every guard was demonstrated capable of failing". Diff of
`negative-controls.json`: the 4 FIELD-PLANE `guard_module_hash` lines
(`3a8e707f...` -> `766053a8...`) and all 19 `recorded_at` dates (2026-12-08 ->
2026-12-09; the recorder restamps every record). The 15 object-plane hashes did not
move (`guards.py` untouched). No hash was hand-edited. The freshness tests are in
both gate runs and pass.

## Not verified

- **Nothing live.** `owner_structure` against a real project is unverified: that
  `GetFieldName(104)` is `"OwningFlid"`, that `get_IntProp(hvo, 104)` returns the
  owning flid for every class (it is what `_placement` already reads, but via the
  class schema), and the cost of one extra structural read per object of the whole
  project. On a failure the gather still completes and reports
  `owner_index_unread`; check that number first in the next live artifact.
- **Whether the 42 residue findings of the cycle-15 pilot disappear.** The rule
  covers singleton, atomic chain and GUID-equal owners; roster-class owners become
  refusals, and collection members with differing GUIDs stay findings.
- **That every LangProject-rooted owner in real data hangs by an `OwningAtom`
  field.** The unit fixtures model LangProject -> LexDb -> list that way; the real
  field types come from the metadata cache at run time.
- No mutation run was made beyond the tests' own negative cases.
- The 2 skips in the controls test files were not inspected (unchanged from
  baseline).

## Open risks

- `SINGLETON_OWNER_CLASSES` holds only `LangProject`. Any other unowned root with a
  per-project GUID is a "different-owner" finding by design until it is enumerated.
- The atomic-chain rule treats "the occupant of the same atomic slot of the same
  owner" as the same object. That is an identity claim about the slot, not about
  the occupant's content; the occupant's own fields are compared only if plane 1
  matched it.
- The live path cannot exercise the natural-key basis until something records an
  identity-remap record.

## Addendum: main-session re-check and read-only live probe (2026-12-09)

Added by the main session after the programmer's report, at `af84a30`.

- Gate re-run by the main session, command `python -m pytest tests/unit -q -p no:cacheprovider -m "not integration and not requires_live_project"`: 1 failed / 6454 passed / 74 skipped / 6 deselected / 13 xfailed, both normally and with `GRAMTRANS_PROJECTS_ROOT=C:\no-such-fieldworks-projects-root`. The one failure in each mode is `test_034_gate_default.py::test_default_gate_constructs_and_confirms_with_no_qapplication`, which fails identically on `e3a8390` (in this worktree and in the main checkout).
- Read-only live probe (both projects opened `writeEnabled=False`, FieldWorks not running, nothing written): Ejagham Mini vs Target in its current pre-transfer state, through `build_field_plane` with the shipped contracts.
  - Owner index: source 15,142 of 15,142 objects, target 10,441 of 10,441; `owner_index_unread` 0 on both sides. The flid-104 `OwningFlid` assumption holds on the live metadata cache.
  - Gather time including the index: 19.5 s source, 8.5 s target.
  - 2,245 same-GUID pairs compared. OwnerPlacement by basis: identity 2,227, atomic-owning-chain 13, singleton 5. Findings 0, refusals 0.
  - The 18 non-GUID passes are what the old verbatim rule reported as wrong-owner findings.
- NOT measured: a post-transfer run. No transfer was executed, so the count of placements that end up refused (natural-key-roster owners) or still found after a real Move is unknown. The cycle-15 figure of 42 was post-transfer and is not directly comparable to 18.
