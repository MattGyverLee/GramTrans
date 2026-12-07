# Cycle 8 -- programmer: owned-class closure walk + contracts-first trial

Worktree 035-engine-gap-ledger, merged with main (cc5e0de). flexicon resolves to D:\Github\_Projects\_LEX\flexicon\flexicon\__init__.py. Projects opened read-only: Ejagham Mini, Mbugwe LizzieHC practice. Script commit: 92bc1ff (pushed, origin/035-engine-gap-ledger). Script: debug/probe_owned_class_walk.py.

## (1) Closure table

Seed S (level 1) = 69 in_scope_classes + 8 IN classes. Frontier = owned-by(S) - S - ruled-OUT, iterated. The fixpoint was reached after level 2: the level-3 frontier is empty. CmObject (untyped StTxtPara.AnalyzedTextObjects) is excluded as not expandable, same as cycle 7.

### Level 1 seed additions (the 8 IN classes)
| class | abstract? | Ej Mini | Mbugwe | create site (Lib) -> category |
|---|---|---|---|---|
| PhCode | no | 34 | 83 | categories.py:16387 (_wire_phoneme_codes, IPhCodeFactory_ref 16427) -> phonemes (post-pass registered at categories.py:16236) |
| CmTranslation | no | 72 | 0 | no direct Create in Lib. owned.py:12-22 and 103-105 say flexicon ExampleOperations.ApplySyncableProperties owns LexExampleSentence.TranslationsOC. Reached through the entry closure (owned walk, categories.py:7711) -> affixes/stems. StTxtPara.Translations (texts): not located in Lib, unverified |
| MoAffixProcess | no | 0 | 74 | categories.py:11527 (_reproduce_affix_process, IMoAffixProcessFactory), called from _walk_entry_allomorphs 11723 -> affixes/stems |
| FsComplexValue | no | 0 | 433 | categories.py:13345 (_add_complex_value, IFsComplexValueFactory) <- _apply_feat_struc_rows 13483 <- _wire_msa_infl_feats 12900 / _wire_owner_feat_strucs 13009. These are post-passes with no single execute_action; the category was not traced |
| PhIterationContext | no | 0 | 14 | categories.py:19399, 19485 (IPhIterationContextFactory in _phon_rule_apply_body) -> phonological_rules (18625). Also held in _PROCESS_UNEXERCISED_CLASSES (10557) on the MoAffixProcess input side |
| PhPhonRuleFeat | no | 0 | 8 | categories.py:17835-17837 (_create_rule_feat, IPhPhonRuleFeatFactory) <- _resolve_rule_rc_item 17859 <- _phon_rule_apply_body (call at 19562) -> phonological_rules |
| CmPerson | no | 1 | 6 | none (CmPerson matches nothing in Lib create paths) |
| CmDomainQ | no | 7938 | 7938 | none (categories.py:4983 and transfer.py:287 state that Questions are out of scope) |

### Level 2 frontier
| class | owner.field | abstract? | Ej Mini | Mbugwe | create site -> category |
|---|---|---|---|---|---|
| CmObject | StTxtPara.AnalyzedTextObjects | yes | 0 | 0 | excluded from the walk (untyped) in the committed script; shown in the first run only |
| FsAbstractStructure | FsComplexValue.Value | yes | 0 | 0 | none (abstract; the concrete FsFeatStruc is already in S) |
| MoCopyFromInput | MoAffixProcess.Output | no | 0 | 193 | categories.py:10526 factory table, built in _reproduce_affix_process (11527 region) -> affixes/stems |
| MoInsertPhones | MoAffixProcess.Output | no | 0 | 165 | categories.py:10527, same path -> affixes/stems |
| MoInsertNC | MoAffixProcess.Output | no | 0 | 0 | none (held in _PROCESS_UNEXERCISED_CLASSES, categories.py:10555) |
| MoModifyFromInput | MoAffixProcess.Output | no | 0 | 0 | none (same skip set, 10555) |
| MoRuleMapping | MoAffixProcess.Output | yes | 0 | 0 | none (abstract) |
| PhContextOrVar | MoAffixProcess.Input | yes | 0 | 0 | none (abstract) |
| PhVariable | MoAffixProcess.Input | no | 0 | 79 | categories.py:10517 factory table -> affixes/stems |

## (2) Frontier classes with NONZERO instances (need a domain ruling)
- MoCopyFromInput: Mbugwe 193 (owned by MoAffixProcess.Output; the engine already builds it).
- MoInsertPhones: Mbugwe 165 (same).
- PhVariable: Mbugwe 79 (owned by MoAffixProcess.Input; the engine already builds it).

All three are children of the IN class MoAffixProcess. The engine already creates them, so a ruling of IN adds no new engine gap. Every other frontier class has 0 instances in both projects (abstract or unexercised).

## (3) Task B: would a contracts-first commit (PhCode + CmTranslation into the floor and the map) turn main red?

CI (.github/workflows/regression.yml) runs on push to main:
1. python .github/scripts/check_suite_baseline.py. This is pytest -m "not integration" over the whole tests tree, including tests/verification and tests/integration, compared against the empty .github/known-failures.txt.
2. tests/unit/test_034_flextools_contract.py
3. tests/unit/test_034_fwglobals_only.py
(The 034/039 shared-exception step does not apply to main.)

Verdict: YES, it turns main RED. The wrapper exited 1 ("New test failures on this branch (SC-011)"): 3 failed, 6808 passed, 148 skipped, 340 deselected.

Red:
- tests/integration/test_object_census.py::TestALockedProjectIsACensusError::test_a_locked_project_is_census_error_exit_7 (got exit code 6, expected 7: CoverageIncomplete / CP-4 fires first). This test is not marked integration, so CI runs it.
- tests/unit/test_035_class_category_map.py::test_class_roster_is_derivable_from_the_inventory_prose ('CmTranslation' is mapped but object-inventory.md TABLE 1 records no create site)
- tests/unit/test_035_class_category_map.py::test_dropping_a_categorys_only_carrier_raises_at_load (DID NOT RAISE: phonemes now has a second carrier)

Green: everything else, including the two 034 contract tests (not individually re-run; the wrapper's pass covers them).

tests/unit alone: 2 failed, 6151 passed (the two class_category_map tests). tests/integration/test_object_census.py with -m "not integration": 1 failed, 497 passed.

derive_class_list() verbatim (floor with the two classes added, additions ledger untouched):
CoverageIncomplete: these classes are in BOTH coverage-floor.json in_scope_classes and the census additions ledger: CmTranslation, PhCode -- an addition must be dropped in the same change that adds it to the floor, so the ledger cannot rot into a second truth source (CP-4)

Probe: with the two classes also removed from CENSUS_ADDITIONS (additions=(MoAffixProcess,) only), the next failure is CP-1: "derivation mismatch ... in the inventory and not the floor: (none); in the floor and not the inventory: CmTranslation, PhCode". The inventory TABLE 1 and TABLE 2 do not list them. After that, the REQUIRED_CLASS_COUNT=72 check would be 71 against the 72 constant (not reached). A green commit therefore needs all of these in one change:
- drop both classes from CENSUS_ADDITIONS;
- add them to object-inventory.md TABLE 1;
- keep REQUIRED_CLASS_COUNT at 72, or edit it deliberately;
- fix or update the two class_category_map tests;
- fix the exit-code test, which depends on the same derive_class_list state.

Trial reverted via git checkout; git status is clean apart from the committed script (92bc1ff).

## (4) Script commit
92bc1ff on 035-engine-gap-ledger, pushed.
