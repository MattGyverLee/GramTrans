# Cycle 9 -- programmer: T045h (+T069) landed on branch

Landing commit 83a030f on 035-engine-gap-ledger, PUSHED to origin (branch in sync). Not merged to main. Live LCM was not used (no project opened); no FLExToolsMCP needed.

## Merge and baseline
- Merge of origin/main (incl. e0f427a): clean, commit 3fa6299.
- Pre-change baseline (check_suite_baseline.py): 6811 passed, 148 skipped, 13 xfailed, 340 deselected, 0 failed. The 4 capability-fingerprint failures in test_035_sweep_safety are GONE.
- Post-change: 6827 passed, 148 skipped, 13 xfailed, 0 failed (+16 = the new test file). New failures: 0. known-failures.txt untouched (empty).

## Changed files (worktree D:/Github/_Projects/_LEX/GramTrans-035-engine-gap-ledger/)
- debug/fullsweep/coverage.py
- specs/035-fullsweep-fidelity/contracts/coverage-floor.json
- specs/035-fullsweep-fidelity/contracts/class-category-map.json
- specs/035-fullsweep-fidelity/object-inventory.md
- specs/035-fullsweep-fidelity/tasks.md (T045h, T069 checked; T044 note updated; LANDED line)
- src/gramtrans/Lib/census.py
- tests/unit/test_035_class_category_map.py
- tests/unit/test_035_t045h_floor_and_class_list.py (new)
- tests/integration/test_object_census.py (docstring only)

## Exclusion-field decision: NEW field `excluded_present_unmeasured`
Reuse of `excluded_not_measurable` was rejected for two reasons. (1) Meaning: it says "abstract, cannot have an instance"; R1's OUT classes can. (2) Coupling: census.py `derive_class_list` treats every `excluded_not_measurable` row as a class the inventory must list (CP-1) and emits a census row for it, so 34 more rows would break CP-1 and change every artifact. The new field is ignored by census.py. In coverage.py: non-empty reason required; floor/not-measurable/new lists pairwise disjoint (raises); duplicate raises; as_dict round-trips; classify_coverage subtracts it at add-or-record and instead emits `present_unmeasured` (status "present-unmeasured", instance count, reason), which makes `reports_clean` False. The 8 R1 abstract classes other than MoForm/MoMorphSynAnalysis are in the new field with "Abstract; no instances can exist." R7: `coverage_claim` = "listed, not compared", `field_loss` = "not measured" in the coverage block; IN classes with no field reader already land in unreachable/NOT-EVALUATED (tested).
OUT set = 34: R1 list minus CmDomainQ (CmDomainQ is IN per the RULED block) plus FsAbstractStructure, MoInsertNC, MoModifyFromInput, MoRuleMapping, PhContextOrVar. R1 reasons verbatim.

## Categories (create site file:line, all in src/gramtrans/Lib/)
| class | categories | site |
|---|---|---|
| PhCode | phonemes | categories.py:16387 (factory :16427) |
| CmTranslation | affixes, stems, texts | owned.py:12-22 (flexicon ExampleOperations); texts.py:1600/1605 SetFree/LiteralTranslation. No direct Create in Lib; texts mapping is proven only by those calls |
| MoAffixProcess | affixes, stems | categories.py:11527, called :11723 |
| FsComplexValue | affixes, stems | categories.py:13345 via :13483 <- :12900/:13009; traced to FsFeatStruc's categories (_FEAT_STRUC_OWNER_CATEGORIES :13000) |
| PhIterationContext | phonological_rules | categories.py:19399, 19485 |
| PhPhonRuleFeat | phonological_rules | categories.py:17835-17837 |
| MoCopyFromInput / MoInsertPhones / PhVariable | affixes, stems | categories.py:10526 / 10527 / 10517 |
| CmPerson, CmDomainQ | [] | no create site; new reason `owned-only-never-created` |
Unmapped test re-pinned ten -> twelve (adds those two). Inventory: nine classes got TABLE 1 rows; CmPerson/CmDomainQ got TABLE 2 rows instead because a TABLE 1 "created by" row would be false. Stale PhCode text fixed at the three places (and G5 item 5).

## derive_class_list()
CP-1 result "match"; required classes = 80, row count 82 (plus MoForm and MoMorphSynAnalysis). Arithmetic: 69 original floor + 11 new + 0 additions = 80. Previously 69 + 3 = 72; net +8 (11 added to floor, 3 removed from ledger), not R3's +4 (R3 assumed 7 IN). Class list: floor of 80 as printed by the run (includes CmDomainQ, CmPerson, CmTranslation, FsComplexValue, MoAffixProcess, MoCopyFromInput, MoInsertPhones, PhCode, PhIterationContext, PhPhonRuleFeat, PhVariable).

## Re-pinned tests
- REQUIRED_CLASS_COUNT 72 -> 80: set to the measured value (derive_class_list raised "derived 80, not 72" first).
- test_the_ten_unmapped... -> twelve_unmapped: +CmPerson, CmDomainQ (owned-only-never-created).
- test_dropping_a_categorys_only_carrier: phonemes now has two carriers, so it deletes PhPhoneme and PhCode (exact, not loosened).
- test_035_coverage floor test (`>= 69`) left as is: a floor lower bound, still true.

## Snapshot decision
tests/integration/_snapshots/census-038-*.json are recorded live output and were NOT edited. Nothing recomputes them against derive_class_list; test_object_census.py:3710 reads only the recorded snapshot, so it is historical evidence of the 72-class census. Left as is; docstring re-scoped saying so. The live ledger's emptiness is asserted in the new unit test.

## Notes for reviewers
- CmDomainQ and CmPerson are `required` gate_scope with engine_can_create True (not in NEVER_CREATED_CLASSES), so a live census will show a shortfall for them unless the target already holds the stock questions. This is the intended "flag a shortfall" behaviour; confirm.
- Git warned LF->CRLF on three files; content unaffected.
