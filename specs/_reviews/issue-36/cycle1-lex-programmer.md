# Issue #36 cycle 1 - lex-programmer

## Diff summary
- src/gramtrans/Lib/categories.py (~3181): `stem_names_dependencies` now returns
  `((GRAM_CATEGORIES, owner_guid),)` from `piece.Owner`; `()` if Owner is None or
  owner has no guid. Docstring mirrors `inflection_classes_dependencies`.
- NEW tests/unit/test_issue36_stem_name_deps.py (4 tests): owner -> exact edge;
  Owner None / absent -> (); owner without guid -> (); stem-name-only seed through
  `closure.walk` + `closure.topological` pulls in the owner POS (pulled_in_by =
  stem name) and orders it first.

## Registry / DependencyKind check
No registry entry or DependencyKind needed. `CLOSURE_EDGES_VERIFIED` rows exist only
for AFFIX/SLOT/TEMPLATE/MSA/PROCESS_RULE kinds; `inflection_classes_dependencies`
(identical shape) has no row, and no test asserts "every non-leaf has a kind". The
registry-gate "unregistered far category raises" test applies only to registered
source categories; STEM_NAMES is not one. No new member added.

## Tests (PYTHONPATH=.../GramTrans-small-4c/src)
- `pytest tests/unit/test_issue36_stem_name_deps.py -q` -> 4 passed
- `pytest tests/unit -q -k "closure or dependenc or registry or 038_foundational or 038_pull or slots"`
  -> 285 passed, 2 skipped, 7 xfailed, 0 failed

## Sweep (per-POS-owned categories)
| Site | Verdict |
|---|---|
| categories.py:2388 inflection_classes_dependencies | already emits owner-POS edge |
| categories.py:3181 stem_names_dependencies | FIXED |
| categories.py:12255 slots_dependencies | already emits owner edge (+ narrow 12291) |
| categories.py:12442 affix_templates_dependencies | already emits owner edge (+ narrow 12488) |
| categories.py:3339 exception_features_dependencies | intentional Phase 0 leaf; its piece is an IFsSymFeatVal (not an owned-by-POS object; ExceptionFeaturesOC holds refs/values), report only |
| categories.py:3034 pos_inflectable_feats_dependencies | RC (reference) collection, tuple piece; not ownership; report only |
| categories.py:1134 gram_categories_dependencies | POS is ownership-leaf by design (docstring) |
No other `*_dependencies` returns () for a per-POS OC category.

## Open items
None. (Note: exception features may deserve an owner-POS/inflection-feature edge
later; docstring at 3339 defers to execute-time GUID lookup.)
