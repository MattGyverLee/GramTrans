# Issue #428 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bugs lack an open PR with unfixed code on `main` (#318/#307 on open **#343**; **#22** epic; **#305** human-only). **#426** already has open **#427**; **#424** has **#425**; **#422** has **#423**. Selected newly filed **#428** — deferred POS→feature reconcile (`_reconcile_deferred_infl_pairs`) still required a wired `_dropped` list.

## Diagnosis

`_reconcile_deferred_infl_pairs` returned immediately when `context._dropped` was unset, so harnesses that wire `context._exec_skips` but omit `_dropped` lost deferred `InflectableFeatsRC` pair failures on `RunReport.extra_skips` (#138 visibility gap). The link pass itself already dual-sinks (#170); reconcile was the remaining hole on the #133 deferred-link ladder.

## Resolution

- Add `_report_infl_reconcile_drop` (dual sink: `dropped` when wired, else `Skip` on `ctx._exec_skips`, category `POS_INFLECTABLE_FEATS`).
- Route reconcile reporting through it; mark pairs settled on successful report for idempotency.
- Host-free tests: `tests/unit/test_issue428_infl_reconcile_exec_skips.py`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue428_infl_reconcile_exec_skips.py tests/unit/test_133_deferred_reconciliation.py -q
```

**NOT live-verified** (host-free unit tests only).

**Verdict: GO** — closes #428, refs #138.