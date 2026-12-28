# Issue #861 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bug without an open PR on unfixed `main` (#22 epic; #305 human-only). Labeled open bugs were #319 (fixed on main) and #456 (infra). Filed and fixed new **P2** **#861** — `_create_sub_entry` treated a non-raising `SubentriesOS.Add` as success (#859 covers the sibling `SensesRS` path on open PR #860).

## Diagnosis

`reversals._create_sub_entry` attaches a factory-created sub-entry with `parent_entry.SubentriesOS.Add(new_sub)` inside the same `try` as factory/create failures (#523). Only raised exceptions produced `_report_reversal_drop` / exec_skips rows; a silent pythonnet/LCM no-op continued into form copy and sense linking as if the sub-entry were on the parent tree.

## Resolution

- Split factory create from collection attach; read back membership via `_collection_already_has` after `Add`.
- Emit `WRITE_FAILED` when read-back misses; log-only when `Add` raised but read-back confirms (#111 parity).
- Unit tests: `tests/unit/test_issue861_reversal_subentries_readback.py`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue861_reversal_subentries_readback.py \
  tests/unit/test_issue523_reversal_apply_exec_skips.py \
  tests/unit/test_issue535_reversal_apply_exec_skips.py -q
```

**NOT live-verified** (host-free fakes only).

## Verdict

**GO**