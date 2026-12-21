# Issue #382 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bugs lack a dedicated open PR with unfixed code on `main` (#22 epic; #305 human-only; #318/#307 on open **#343**; never-silent batches on open **#360**–**#381**). Filed and fixed new **P2** **#382** — **#138** dropped-record sink for `ExceptionFeaturesOC` WRITE_FAILED reporting.

## Diagnosis

`_try_add_exception_features_oc_member` (issue **#132**) logged and appended a `DroppedItemRecord` only when `dropped is not None`. Callers that wire `context._exec_skips` but omit the per-run drop collector lost the loss on the Move report — the same visibility gap **#378**/**#380** closed for lexical-relation enumeration and morph-bundle ref wiring.

## Resolution

- Thread optional `context` into `_try_add_exception_features_oc_member`.
- When `dropped` is wired: unchanged `DroppedItemRecord` path.
- Otherwise append `Skip(DEPENDENCY_UNRESOLVED)` on `context._exec_skips` (`GrammarCategory.GRAM_CATEGORIES`, POS GUID).
- `exception_features_execute_action` sets `recorded=True` when either sink is wired.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue382_exception_features_drop_sink.py \
  tests/unit/test_issue132_exception_features_oc_add.py -q
```

**Verdict: GO** — closes #382 (host-free unit tests only; not live-verified).