# Cycle 3 - lex-programmer

## Diff summary per file
- tests/unit/test_categories_exception_features.py: renamed test_dependencies_returns_empty_tuple -> test_dependencies_returns_owner_pos_edge (asserts ((GRAM_CATEGORIES, "pos-aaa"),)); added test_dependencies_none_owner_returns_empty_tuple, test_dependencies_non_tuple_piece_returns_empty_tuple. GrammarCategory was already imported.
- tests/unit/test_categories_pos_inflectable_feats.py: same rename and the same two added tests.
- tests/unit/test_issue36_stem_name_deps.py: tripwire now asserts CLOSURE_EDGES_VERIFIED is non-empty, and checks every field of every row (category, producer, dependency_category, verified_by) against STEM_NAMES (enum and its raw string value). Message names follow-up "register owner-POS closure edges".

## Unit suite counts
4909 passed, 0 failed, 81 skipped, 14 xfailed.

## Deviations
- Row shape is {category, producer, dependency_category, verified_by}; the check compares each value to STEM_NAMES rather than only strings, since the fields are enums/callables.
- No src/ files touched.
