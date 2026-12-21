# Issue #380 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bugs lack a dedicated open PR on `main` (#22 epic; #305 human-only; #318/#307 on open **#343**; never-silent entry/reversal/lexrel batches on open **#360**–**#379**). Filed and fixed new **P2** **#380** — **#138** dropped-record sink for morph-bundle reference wiring.

## Diagnosis

`wordforms._wire_ref` logged setter failures but appended a `DroppedItemRecord` only when `dropped is not None` (issue #168). Callers that omit the per-run drop collector — while still wiring `context._exec_skips` for the run report — lose the loss entirely, matching the Preview-vs-Move gap #378 fixed for lexical-relation enumeration.

## Resolution

- Extract `_report_bundle_ref_set_failure`: existing drop row when `dropped` is wired; otherwise one `Skip(DEPENDENCY_UNRESOLVED)` on `ctx._exec_skips` (`GrammarCategory.TEXTS`).
- Thread `ctx` from `apply_morph_bundles` into `_wire_ref`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue380_bundle_ref_drop_sink.py \
  tests/unit/test_issue168_wordform_category_cast.py::test_bundle_ref_set_failure_is_reported -q
```

**Verdict: GO** — closes #380 (host-free unit tests only; not live-verified).