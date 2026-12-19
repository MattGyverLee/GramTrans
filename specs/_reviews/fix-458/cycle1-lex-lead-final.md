# Issue #458 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bug without an in-flight PR (**#318**/**#307** on open **#343**; **#22** epic; **#305** human-only). Filed and fixed new **P2** **#458** — Preview hung-data plan legs (`PhoneEnvRC`, `StemNameRA`, APR copy-set members) silent when `context._dropped` is absent but `context._exec_skips` is wired; sibling to open **#454** (MsEnv Preview plan) and **#408** (Move reproduce).

## Diagnosis

`plan_allomorph_hung_data_decisions` routes unresolved environments, stem names, and APR members through `_append_dropped(dropped, …)` only. Harnesses that wire `context._exec_skips` with `dropped=None` therefore lost those rows from `RunReport.extra_skips`.

## Resolution

- Added `_report_owned_plan_drop` / `_skip_category_for_owned_plan` (same precedence as **#454**: `context._dropped` → `context._exec_skips` → local list).
- Routed `_plan_phone_env_rc_decisions`, `_plan_stem_name_ra_decision`, and `_plan_aprs_for_allomorph_decisions` report sites through `_report_owned_plan_drop`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue458_hung_plan_exec_skips.py -q
```

**Verdict: GO** — closes **#458**; refs **#138**, **#454**, **#408**.