# Cycle 1 -- lex-qc -- issue #36

(lex-qc has no Write tool; the main session saved its returned report verbatim.)

QC REVIEW, issue #36 (cycle 1). Score 72/100. Recommend FIX ISSUES.

Limits: I had no shell, so I could not run git diff or pytest. I read categories.py and the test file directly. Pattern-audit and live-evidence gates were not assessed. The live gate may apply, since this is an Operations-adjacent dependency producer. I did not read the commit body.

## P0
- categories.py:16746-16750 and :16240. `closure_dependencies_for` calls only producers registered in CLOSURE_EDGES_VERIFIED. Nothing reads `bundle["dependencies"]`, per the comments at :13804, :14466 and :16240. STEM_NAMES has no registry row, so the new edge at :3181 is dead in the production closure and plan path. The fix is correct as a function but has no runtime effect.
  - The tests (test_issue36_stem_name_deps.py:28-41) call `stem_names_dependencies` directly through a hand-built `deps` lambda. They bypass `closure_dependencies_for`, so they cannot catch this.
  - The programmer report's "no registry entry needed" argument is not enough. `inflection_classes_dependencies` has the same blind spot.
  - The decision is whether to add a DependencyKind and a narrow `stem_names_pos_dependencies` wrapper plus a registry row, as SLOT_TO_POS did. If not, the report must say the fix is a latent producer fix only.

## P1
- Sweep verdicts at :3339 and :3034 rest on a wrong premise. The enumerators yield `(pos_guid, val)` tuples (:3028, :3343), not IFsSymFeatVal pieces.
  - `exception_features_dependencies` (:3349): ExceptionFeaturesOC is an owning collection. gram_categories_dependencies' docstring (:1135) says the POS owns exception features outright. The owner guid is `piece[0]`. This is the same bug class as #36 and is not "report only".
  - `pos_inflectable_feats_dependencies` (:3034): InflectableFeatsRC is a reference, but the executor still needs the owning POS (preview.py:1283), and `piece[0]` carries it. Its docstring covers only the feature edge. Both should be [HIGH] siblings, not dismissed.

## P2
- Shape (check 1): the body is identical to :2388 and :12265, including the None-owner and no-guid fallbacks. Pass.
- Docstring (check 2): accurate.
- :1135, `gram_categories_dependencies` docstring: "none of those is a closure edge" is now misleading. Reword it to say POS has no edge to its owned items, while owned items have an edge to POS.
- Tests (check 4): tests 1-3 are real but small. Test 4 only exercises `closure.walk` with the producer, not the registry path.
- Cycle (check 6): no risk. POS dependencies (:1134 onward) point to feature structure types and inflection features, never to stem names.
