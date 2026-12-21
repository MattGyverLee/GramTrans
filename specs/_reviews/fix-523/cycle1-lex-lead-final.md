# Issue #523 — lex-lead cycle 1 (final)

## Issue selection

Open P0/P1 bugs without an open PR: none actionable (#22/#305 epics; #318/#307 on open **#343**; #331 on open **#520**).

Selected newly filed **#523** (P2, `#138` never-silent slice): reversal index create, sub-entry create, and per-entry `apply_reversals` guard drops lost when `dropped` is omitted but `ctx._exec_skips` is wired. Stacked on open **#522** (`fix-521`).

## Diagnosis

PR **#522** introduced `_report_reversal_drop` for formless and top-level `ReversalEntries.Create` failures but left three Move apply paths on bare `dropped.append(...)`. Harnesses that wire `RunReport.extra_skips` via `context._exec_skips` without a `dropped` list therefore miss index-level create failures (#78), sub-entry factory failures, and the outer `apply_reversals` safety net — violating SC-010.

## Resolution

- Thread `ctx` into `_ensure_target_index` and route its create-failure record through `_report_reversal_drop`.
- Route `_create_sub_entry` create-failure record through `_report_reversal_drop` (formless sub-entry already did).
- Route `apply_reversals`' per-decision `except Exception` record through `_report_reversal_drop`.

Out of scope: plan-time drops in `plan_reversals` (Preview always wires `_dropped`); `_set_reversal_form_alt` (**#436**, open **#437**).

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue523_reversal_apply_exec_skips.py \
  tests/unit/test_issue521_reversal_formless_exec_skips.py -q
```

**Verdict: GO** — closes #523.