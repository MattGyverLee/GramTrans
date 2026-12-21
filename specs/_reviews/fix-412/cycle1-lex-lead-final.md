# Issue #412 — APR hung-data exec_skips sink — lex-lead cycle 1 (final)

## Issue selection

No open **P0** bugs. Open **P1** without a PR: **#318** / **#305** / **#22** (human-only or covered by open **#343**). Filed and fixed new **P2** **#412** — **#138** dropped-record sink for ad-hoc prohibition rule (APR) hung-data in `Lib/owned.py`.

Distinct from open **#408**–**#411** (PhoneEnvRC / MsEnv / pictures / MSA slices).

## Diagnosis

`_reproduce_one_apr` and `_plan_aprs_for_allomorph_decisions` appended `DroppedItemRecord` rows only through `_append_dropped`, which requires a wired `dropped` list. Harnesses that wire only `context._exec_skips` lost APR member-missing and create/link failures from `RunReport.extra_skips`.

## Resolution

- Add `_append_owned_drop` / `_skip_category_for_owned` (MoAlloAdhocProhib → `ADHOC_COMPOUND_RULES`).
- Route APR member and create-failure reports through it; thread `ctx` into APR `_drop_failed_write` / `_link_resolved_item` calls.
- Guard `_wipe_stale_apr_dropped_records` when `dropped` is `None`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue412_apr_exec_skips.py -q
```

**Verdict: GO** — refs #412, #138, #316.