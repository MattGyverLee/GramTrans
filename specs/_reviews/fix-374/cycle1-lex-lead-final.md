# Issue #374 — lex-lead cycle 1 (final)

## Diagnosis

**Issue selection (cron):** No open **P0/P1** bugs lack a dedicated open PR on `main` (**#22** epic; **#305** human-only; **#318** on open **#343**). Filed and selected new **P2** **#374** — never-silent sense sync in entry closure.

After `ILexSenseFactory.Create` in `_walk_lex_entry_closure`, `GetSyncableProperties` / `ApplySyncableProperties` failures were caught with `except (AttributeError, TypeError): pass`, leaving a hollow sense with no `DroppedItemRecord` (**#331** covers only `Create` failure).

## Resolution

- `_report_dropped_sense_sync_failure` records `sense sync failed: {ExcType}: {msg}` on the source sense GUID.
- Broad `except Exception` on the sync block; successful path unchanged.

## Verification

- `tests/unit/test_issue374_sense_sync_drop.py` (1 test)

**Verdict: GO** — closes #374 (host-free unit test only; not live-verified).