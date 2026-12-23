# Issue #619 — pos_inflectable_feats missing plan binding exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (**#22**/**#305** human; never-silent **#138** train **#577–#617** on open **#578–#618**).
- **Filed and fixed:** **#619** (P2, **#138** / T033) — `pos_inflectable_feats_execute_action` skipped when `feature_category_links` binding is absent without appending to `context._exec_skips`, unlike unresolved owner POS on sibling POS-owned reference wirers (**#599**, **#613**, etc.).

## Diagnosis

The single-writer model (**#133**) records InflectableFeatsRC link intent into `RunPlan.feature_category_links`. When `_binding_map` returns `None` (no `_run_plan` / direct attribute), execute returned `ActionOutcome.skipped(..., recorded=False)` only. Exec-skips-only Move harnesses treated the wiring failure as a clean skip with no run-report entry.

## Resolution

- On missing binding, append `Skip(DEPENDENCY_UNRESOLVED)` on `GrammarCategory.POS_INFLECTABLE_FEATS` with the compound `source_guid`.
- Set `recorded=True` on the skipped outcome when `_exec_skips` is wired.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue619_pos_inflfeats_binding_exec_skips.py \
  tests/unit/test_133_pos_inflfeats_single_writer.py -q
```

**Verdict: GO** — closes **#619**; refs **#138**, **#133**, **#428**.