# Issue 36 cycle 2 - programmer report

## Diff (src/gramtrans/Lib/categories.py)
- gram_categories_dependencies docstring (~:1135): reworded; POS has no edge TO owned items, owned items carry the edge to the POS.
- pos_inflectable_feats_dependencies (~:3043): now yields (GRAM_CATEGORIES, piece[0]); () for non-tuple or falsy owner. Latent-edge docstring.
- stem_names_dependencies (~:3200): docstring only (latent, not registered in CLOSURE_EDGES_VERIFIED).
- exception_features_dependencies (~:3375): now yields (GRAM_CATEGORIES, piece[0]); same fallbacks. Latent-edge docstring.

## Tests (tests/unit/test_issue36_stem_name_deps.py)
Added: owner-edge and None/short-piece fallback tests for both siblings (4), plus a tripwire test that STEM_NAMES is not a "category" in any CLOSURE_EDGES_VERIFIED row.

## Cycle check
No cycle. POS_INFLECTABLE_FEATS -> GRAM_CATEGORIES -> {FEATURE_STRUCT_TYPES, INFLECTION_FEATURES}; feature_struct_types -> INFLECTION_FEATURES; inflection_features -> (). Nothing points back at POS_INFLECTABLE_FEATS or EXCEPTION_FEATURES. Same holds for EXCEPTION_FEATURES.

## Unit suite
2 failed, 4903 passed, 81 skipped, 14 xfailed.
Failures (outside my files, so NOT fixed; STOPPING per brief):
- tests/unit/test_categories_exception_features.py::test_dependencies_returns_empty_tuple
- tests/unit/test_categories_pos_inflectable_feats.py::test_dependencies_returns_empty_tuple (line 163)
Both assert the old () return for a (pos, obj) piece. They need updating to expect ((GRAM_CATEGORIES, pos),).

## Deviations
- Brief said to "keep existing edges", but both siblings previously returned () with no feature edge, so there was nothing to keep. I added only the owner edge and did not invent a feature edge (the pos_inflectable_feats docstring notes inflection_features already runs earlier).
