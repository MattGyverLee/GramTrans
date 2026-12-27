# Issue #788 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bug on `main` lacked an open fix PR (#305/#456 are **ready-for-human**; **#786** on open **#787**). Filed and fixed **#788** — `_report_infl_reconcile_drop` throwaway `dropped=[]` vs `context._exec_skips` (defect class from **#428** / **#138**).

## Diagnosis

The helper preferred a non-`None` closure-local `dropped` list before `context._exec_skips`. Harness-shaped calls with `dropped=[]` hid deferred `InflectableFeatsRC` reconcile losses even though #428 tests covered `dropped=None` on `context._dropped`.

## Resolution

- Canonical precedence: `context._dropped` → `context._exec_skips` → local `dropped`.
- Test: `tests/unit/test_issue788_infl_reconcile_throwaway_exec_skips.py`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue788_infl_reconcile_throwaway_exec_skips.py \
  tests/unit/test_issue428_infl_reconcile_exec_skips.py -q
```

**NOT live-verified** (host-free unit tests only).

**Verdict: GO** — closes #788, refs #138.