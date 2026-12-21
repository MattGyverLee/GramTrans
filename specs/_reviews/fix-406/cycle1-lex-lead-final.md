# Issue #406 — MsEnvFeaturesOA exec_skips sink — lex-lead cycle 1 (final)

## Issue selection

No open **P0** bugs. Open **P1** without a PR: **#318** / **#307** (covered by open **#343**), **#305** and **#22** (ready-for-human). Filed and fixed new **P2** **#406** — **#138** dropped-record sink for feature 028 `MsEnvFeaturesOA` reporting in `Lib/owned.py`.

No open PR covered this site (distinct from **#307** Preview/Move parity and create/assign drops when `dropped` is wired).

## Diagnosis

`_drop_msenv_field`, `_drop_msenv_spec`, and `_report_lost_msenv_type` appended `DroppedItemRecord` rows only through `_append_dropped`, which requires a wired `dropped` list. Harnesses and callers that wire only `context._exec_skips` therefore lost MsEnv reproduction failures from `RunReport.extra_skips` — the same **#138** visibility gap closed for pictures (#404) and MSA (#402).

## Resolution

- Add `_append_msenv_drop` — drop list when wired, else one `Skip(DEPENDENCY_UNRESOLVED)` on `ctx._exec_skips` (closure category, default `AFFIXES`).
- Route the three MsEnv report helpers through it; thread `ctx` from Move and Preview legs.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue406_msenv_exec_skips.py -q
```

**Verdict: GO** — refs #406, #138, #307 (reporting slice only; host-free unit tests).