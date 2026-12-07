# Cycle 7 -- Explore: code impact map for T045h / T045g (2026-12-07)

*Saved verbatim by the main session from the Explore agent's returned report (the agent cannot write files).*

**Summary.** T045h can't be done by editing contracts alone. The floor loader ignores unknown keys, so a new exclusion list needs code changes in coverage.py. Adding PhCode and CmTranslation also has to update object-inventory.md TABLE 1/2 and CENSUS_ADDITIONS in the same change, or the census raises.
**T045g:** the allowlist-consumption fact exists at runtime but is never passed to `verdict_for_guard_results`. Signatures match only on reason strings. No GitHub issue-open checker exists anywhere in the repo.

All paths are under the worktree `D:/Github/_Projects/_LEX/GramTrans-035-engine-gap-ledger`.

1. **Unknown keys and where a new exclusion list lives.**
   - `load_coverage_floor` (`debug/fullsweep/coverage.py:210-292`) reads only `schema_version`, `in_scope_classes`, `excluded_not_measurable` and `known_absent_corpus_wide`. Any other key is silently dropped, not rejected.
   - The "add it to in_scope_classes, or record why" contradiction (`:641-652`) subtracts only `floor.excluded_not_measurable`. The `:567` check is about reachable-only-through-excluded classes, not exclusions.
   - You can't reuse `excluded_not_measurable`:
     - `tests/unit/test_035_coverage.py:383-391` pins it to exactly {MoForm, MoMorphSynAnalysis}, with "abstract" in each reason.
     - `src/gramtrans/Lib/census.py:760-772` turns every member into an `ABSENT_BY_CONSTRUCTION` advisory row.
     - MoAffixProcess is also in CENSUS_ADDITIONS, so it would get two rows and fail CP-2 (`census.py:574-582`).
   - **A code change is required:**
     - a new field on `CoverageFloor` (`:166-170`);
     - parsing with a non-empty-reason check and an overlap check against in_scope (`:248-291`);
     - round-tripping it in `as_dict` (`:199-207`);
     - subtracting it at `:642`.

2. **What a class-category-map.json entry needs.**
   - Each row needs `class`, `owning_feature_system`, `categories` and `unmapped_reason`. Exactly one of `categories` or `unmapped_reason` may be set (`coverage.py:1052`).
   - `categories` must use `category_vocabulary` names. An `unmapped_reason` must be a key in `unmapped_class_reasons` (`:1060`).
   - A multi-category class just lists several categories; PartOfSpeech's row (around JSON line 683) has `["gram_categories","pos"]`.
   - A class with no category uses `categories: []` plus an `unmapped_reason` token.
   - `assert_covers_floor` (`:935-956`) and the test at `test_035_class_category_map.py:89` require the map's classes to equal the floor's.
   - **Inventory catch:** `:116-149` says a mapped class missing from TABLE 1 must carry an `unmapped_reason`. `:152-166` pins exactly ten unmapped classes, so a TABLE 2-only PhCode would break it. Give both classes TABLE 1 rows with real categories.
     - PhCode now has a create site: `_wire_phoneme_codes`, `categories.py:16283` (T121, runs after the PHONEMES category). The object-inventory.md text at :202, :300 and :407 saying PhCode is never created is out of date.
     - CmTranslation is created through flexicon's examples path, so it goes under stems/affixes.

3. **Field dispatch with no accessor.**
   - Neither class is in `CLASS_TO_ACCESSOR` or `POSSIBILITY_GENERIC_CLASSES` (`field_dispatch.py:243-312`). `partition_dispatchable` (`:346-351`) puts them in `unreachable` as "not yet mapped" (the state with neither table).
   - `fieldplane.py:1094-1095` stores that as `undispatchable_classes`. `distortion.unhandled_subtypes` (`distortion.py:202-211`) emits a named, counted record with `reduced_to_equal_comparison: False`, so UNHANDLED-SUBTYPE passes (`guards.py:525-558`).
   - Only a direct `field_source` call would raise (`:502`), and nothing makes that call.
   - Coverage puts them in `never_attempted` (present-but-never-compared, `coverage.py:622-630`), which sets `reports_clean=False`. That lands on the artifact only; no guard reads it.
   - This already happens today, because the field plane enumerates every class present. The projection sums per category, so PhCode's zero comparisons don't turn the phonemes category vacuous as long as PhPhoneme was compared.

4. **Tests pinning the counts or class set.**
   - `test_035_coverage.py:377`: `len >= 69` (a lower bound, safe to grow).
   - `test_035_coverage.py:364`: known-absent set.
   - `test_035_coverage.py:385`: excluded set.
   - `test_035_class_category_map.py:89`: map/floor set equality.
   - `test_035_class_category_map.py:155`: the ten unmapped classes.
   - `test_035_class_category_map.py:175`: the never-created four.
   - `test_035_class_category_map.py:228`: the eight categoryless categories.
   - `test_035_field_dispatch.py:274`: `>= 45` dispatchable.
   - No test pins 71; it appears only in the comment at `coverage.py:745`. The real hard pin is `census.REQUIRED_CLASS_COUNT = 72` (`census.py:359`).

5. **CENSUS_ADDITIONS vs the floor.** No test cross-checks them; the snapshot tests only read frozen artifacts (`test_object_census.py:3701-3711`). The runtime `derive_class_list` checks three things:
   - **CP-4** (`census.py:699-708`): a class in both the floor and CENSUS_ADDITIONS raises COVERAGE_INCOMPLETE (exit 6). So if PhCode and CmTranslation reach the floor without T069's removal in the same change, the census breaks.
   - **CP-1** (`:711-732`): floor classes must appear in inventory TABLE 1/2 (`DERIVATION_TABLES`, `:272`). Both classes are currently only in TABLE 3, so this raises too.
   - **Count** (`:778`): adding 2 to the floor and removing 2 from additions keeps 71+1=72. If only one side changes, the count goes to 74 or 70 and raises.

6. **Callers of `verdict_for_guard_results`.**
   - The only production caller is `debug/run_fullcopy_sweep.py:1277`, which passes no `allowlist_consumed`, so it defaults to PASS_WITH_ALLOWLIST.
   - The fact is available there but never used: `allowlist_matcher` (per project, `:963-965`, passed to the reconciler at `:1115`) has `.counts` and `.hits()` (`allowlist.py:305-323`), and the accounting has a BUCKET_DROPPED_ALLOWLISTED count.
   - Every other caller is a test: `test_035_guards.py`, `test_035_negative_controls.py`, `test_035_run_context_wiring.py:530`, `test_035_t045b_guard_inputs.py:769,791`, and `test_035_verdict_assignment.py`.

7. **Verdict token for a stale or invalid ledger.**
   - Use `ALLOWLIST_INVALID` (exit 8). The contract (`verdict-exit-model.md` table) assigns it to an entry that is "malformed, expired, unowned, capless, over-broad, or stale".
   - It isn't wired anywhere: `LossAllowlistInvalid` from `:964` just propagates, so the verdict has to be assigned outside `verdict_for_guard_results` (its docstring `:186-197` says so).
   - `GUARD_FAILURE_VERDICT` (`guards.py:1071`) maps guard names only. Totality is pinned in `test_035_verdict_assignment.py:57-81,125` and `test_035_verdict_order.py:89-97` (`len == 10`). A new token would break those and the asserts at `verdict.py:51,72`. Adding a guard would break the fifteen-guard checks.

8. **What a signature matches.**
   - Each signature has only `id`, `pattern`, `kind`, `rationale`, `evidence` and an optional `mandatory_minimum_member` flag. No class or field.
   - `guards.py:874-883` runs `re.search(pattern, reason, IGNORECASE)` over `ctx.drop_reasons`, a flat list of reason strings (`run_fullcopy_sweep.py:226-240`).
   - There is no (class, field) hook. Drop records do carry `field_name`, used in `compare.py:317-320`. The precedence ("signatures before the allowlist") stated in the JSON is not implemented in the matcher.

9. **Reusable allowlist.py helpers.**
   - Reusable: `pattern_offenders` (`:82`), the `from_json` checks for required/non-null fields, pattern refusal, and a non-empty `projects` (`:108-187`), the exact-match `covers` (`:189`), the duplicate-id and missing-file handling (`:204-238`), and the `counts`/`hits()` shape for the stale check.
   - There is no tracking-issue-open checker anywhere. No code uses the gh CLI or the GitHub API; `docs/agents/issue-tracker.md` is documentation only.

10. **Per-(class, field) loss output today.**
   - `FieldPlaneComparator.value_findings()` rows (`fieldplane.py:767-786`) have the keys `{phase, class, category, field, source_value, target_value, verdict, kind, subtype, guid, detail}`.
   - A loss is `subtype == "absent-from-target"` (`:473-486`); other findings use verdicts like DISTORTED. They are added to `artifact.findings` (`run_fullcopy_sweep.py:705`).
   - Per-class, per-field counts are at `counters["fields"][field] = {performed, findings, refused}` (`:738-764`), published as `comparisons.per_class`.
   - Also per class: `ClassFieldCoverage.engine_omitted` (model minus syncable fields, `debug/fullsweep/census.py:277`), published as `engine_omitted_by_class`. These fields are never compared, which conflicts with amended FR-052.
   - A ledger matcher should group `value_findings` by (class, field).
