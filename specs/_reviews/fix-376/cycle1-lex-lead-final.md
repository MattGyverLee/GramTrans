# Issue #376 — lex-lead cycle 1 (final)

## Diagnosis

**Issue selection (cron):** No open **P0/P1** bugs lack a dedicated open PR on `main` (#22 epic; #305 human-only; #318/#307 on open **#343**). Filed and selected new **P2** **#376** — never-silent entry/allomorph flexicon sync in the closure walk (**#374** covers sense sync on open **#375**).

In `_walk_lex_entry_closure`, `LexEntry.GetSyncableProperties` / `ApplySyncableProperties` failures were caught with `except (AttributeError, TypeError): pass`, leaving a GUID-created entry hollow with no `DroppedItemRecord`. In `_walk_entry_allomorphs._mk`, the allomorph sync block used the same swallow after a successful `create_with_guid`.

## Resolution

- `_report_dropped_entry_sync_failure` and `_report_dropped_allomorph_sync_failure` record `sync failed: {ExcType}: {msg}` on the source GUID.
- Broad `except Exception` on both sync blocks; successful paths unchanged.

## Verification

- `tests/unit/test_issue376_entry_allomorph_sync_drop.py` (2 tests)

**Verdict: GO** — closes #376 (host-free unit tests only; not live-verified).