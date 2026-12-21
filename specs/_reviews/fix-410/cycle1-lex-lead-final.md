# Issue #410 — MsEnv POS + StemNameRA exec_skips sink — lex-lead cycle 1 (final)

## Issue selection

No open **P0** bugs. Open **P1** without a PR: **#318** / **#305** / **#22** (human-only or covered by open **#343**). Filed and fixed new **P2** **#410** — **#138** dropped-record sink for `MsEnvPartOfSpeechRA` and `StemNameRA` in `Lib/owned.py`.

No open PR covered this site (distinct from **#408** PhoneEnvRC/PositionRS/InflectionClassesRC and **#406** MsEnvFeaturesOA).

## Diagnosis

`_reproduce_msenv_pos_ra`, `_plan_msenv_pos_ra`, `_reproduce_stem_name_ra`, and `_plan_stem_name_ra_decision` appended `DroppedItemRecord` rows only through `_append_dropped`, which requires a wired `dropped` list. Harnesses that wire only `context._exec_skips` lost those failures from `RunReport.extra_skips`.

## Resolution

- Add `_append_owned_drop` — drop list when wired, else one `Skip(DEPENDENCY_UNRESOLVED)` on `ctx._exec_skips`.
- Route the four MsEnv-POS / StemNameRA report sites through it; thread `ctx` into `_drop_failed_write` for MsEnv POS assignment failures.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue410_msenv_pos_stem_exec_skips.py -q
```

**Verdict: GO** — refs #410, #138, #316.