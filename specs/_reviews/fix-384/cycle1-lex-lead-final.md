# Issue #384 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bugs lack a dedicated open PR with unfixed code on `main` (#22 epic; #305 human-only; #318/#307 on open **#343**; never-silent batches on open **#360**–**#383**). Filed and fixed new **P2** **#384** — **#138** dropped-record sink for struct-type create `FeaturesRS.Add` failures.

## Diagnosis

`_record_features_rs_add_failure` (issue **#132**) appended a `DroppedItemRecord` only when `context._dropped` was wired. Callers that attach `context._exec_skips` but omit the per-run drop collector lost the loss on the Move report — the same visibility gap **#382**/**#378**/**#380** close for other writers.

## Resolution

- Extend `_record_features_rs_add_failure` with an exec-skips fallback: `Skip(DEPENDENCY_UNRESOLVED)` on `context._exec_skips`, keyed by struct-type GUID and category (`FEATURE_STRUCT_TYPES` / `PHON_FEAT_TYPES`).
- Pass `category` from `feature_struct_types_execute_action` and `phon_feat_types_execute_action`.
- Host-free tests in `tests/unit/test_issue384_featuresrs_add_drop_sink.py`; regression with `test_issue132_featuresrs_create_add.py`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue384_featuresrs_add_drop_sink.py \
  tests/unit/test_issue132_featuresrs_create_add.py -q
```

**Verdict: GO** — closes #384 (host-free unit tests only; not live-verified).