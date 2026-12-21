# Issue #361 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bugs lack a dedicated open PR on unfixed `main` (**#22** epic; **#305** human-only; **#318**/**#307** on open **#343**; **#359** on **#360**). Filed and fixed new **P2** **#361** (never-silent gap on reversal `SensesRS` linking).

## Diagnosis

`reversals._link_remaining_senses` is the single primitive that links copied senses onto reversal entries after create/reuse. Its docstring promised “never raises,” but `(AttributeError, TypeError)` from `SensesRS.Add` used bare `pass`, so a failed link left the entry under-linked with no `DroppedItemRecord` — unlike plan-time omissions (`member not in copy set`).

## Resolution

- Thread `dropped`, `owner_guid`, and `owner_label` through Move call sites (`_apply_one_entry`, `_create_top_level_entry` reuse path, `_create_sub_entry`).
- On `Add` failure: log warning + `append_dropped_once` with `field_name=SensesRS`, reason `SensesRS link failed: {ExcType}: {msg}`.
- Host-free tests: `tests/unit/test_issue361_reversal_senses_link.py`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue361_reversal_senses_link.py -q
```

**NOT live-verified** (host-free fakes only).

## Verdict

**GO**