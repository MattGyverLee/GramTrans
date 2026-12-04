# QC Report: GramTrans #36, cycle 2

(lex-qc has no Write tool; the main session saved its returned report verbatim.)

**Score: 91/100. Recommendation: APPROVE, after the two stale tests are updated.**

I had no shell, so I could not run the suite or `git status`. Check (5) rests on the programmer's report and my own reads.

## Checks
1. **Siblings and indexing: pass.**
   - `pos_inflectable_feats_dependencies` (categories.py:3037-3052) and `exception_features_dependencies` (:3368-3383) both emit `(GRAM_CATEGORIES, piece[0])`.
   - `piece[0]` is the pos_guid, which matches what enumerate_source yields (:3031 and :3362).
   - Nothing was dropped. Both functions previously returned `()`, as the programmer says.
   - Guards cover a non-tuple, a wrong length and a falsy owner.
2. **Cycles: none.** The POS edge goes to GRAM_CATEGORIES. `gram_categories_dependencies` (:1134-1160) only returns FEATURE_STRUCT_TYPES and INFLECTION_FEATURES edges, so nothing points back.
3. **Docstrings: honest.** All three say the edge is "NOT registered ... does not consult it today ... Nothing here guarantees ordering." The :1135 text correctly says the owned items carry the edge, not the POS.
4. **Tripwire: sound, with a gap.** It iterates `CLOSURE_EDGES_VERIFIED`, a dict of row dicts keyed by "category" (:16455-16457). It fires if STEM_NAMES is registered as a walked category.
5. **File scope: not verified.** The programmer reports only categories.py and the #36 test file were touched.
6. **Real behaviour: mostly.** The tests call the real functions. The walk test uses `closure.walk` and `closure.topological`, but with a stubbed `deps` callback that bypasses `closure_dependencies_for`. This is acceptable given the latency, and it is not mislabelled.

## Issues
- **P1: tests/unit/test_categories_exception_features.py `test_dependencies_returns_empty_tuple`.** It asserts the old `()` return and fails.
- **P1: tests/unit/test_categories_pos_inflectable_feats.py:163 `test_dependencies_returns_empty_tuple`.** Same problem.
- **Resolution for both P1s:** updating them to expect `((GRAM_CATEGORIES, pos),)` is correct, because the old assertion encoded the bug. Do it as a pre-merge step in the same commit, and rename the tests since they no longer test an "empty tuple". Add a case where the owner is None and the result is still `()`.
- **P2: tests/unit/test_issue36_stem_name_deps.py:78-84.** The tripwire only checks the `category` field. A row whose `far`/`edge` target is STEM_NAMES, or one that registers by another key, would slip past. It is also vacuous if the dict is empty, so add `assert CLOSURE_EDGES_VERIFIED`.
- **P2: categories.py:3207-3211.** `stem_names_dependencies` reads `Owner` directly. The POS siblings read the tuple. The owner shapes differ, and no test uses a real LCM owner, which is acceptable here.
