# Issue #454 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bug without an in-flight PR (**#318**/**#307** on open **#343**; **#22** epic; **#305** human-only). Filed and fixed new **P2** **#454** — Preview `_plan_inflection_classes_rc` and `_plan_position_rs` silent when `context._dropped` is absent but `context._exec_skips` is wired; sibling to open **#408** Move reproduce legs.

## Diagnosis

Both Preview twins reported out-of-closure / missing-target losses only through `_append_dropped(dropped, …)`. Host-free harnesses that wire `context._exec_skips` with `dropped=None` therefore lost those rows from `RunReport.extra_skips`, unlike the Move paths addressed in **#408**.

## Resolution

- Added `_report_owned_plan_drop` / `_skip_category_for_owned_plan` (same precedence as **#452**: `context._dropped` → `context._exec_skips` → local list).
- Routed the two Preview plan report sites through `_report_owned_plan_drop`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue454_msenv_plan_exec_skips.py -q
```

**Verdict: GO** — closes **#454**; refs **#138**, **#408**.