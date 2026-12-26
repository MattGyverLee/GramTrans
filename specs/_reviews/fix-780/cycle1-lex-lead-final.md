# Issue #780 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open labeled bugs without PR:** #319 and #456 have open or human-only tracks; all `throwaway dropped=[]` slices already have open PRs.
- **Chosen:** **#780** (P2, `#138`): `_overwrite_msa_slots` snapshot read failure returned after `Warning` only — no `Skip` / `DroppedItemRecord` / `AffixSlotLinkRecord` (#130 gap).

## Diagnosis

The guarded OVERWRITE slot re-sync documents snapshot → resolve → clear/add → read-back. Unresolved slots and write/read-back failures already report on all three surfaces; snapshot `except` was the lone early exit that left `RunReport` clean.

## Resolution

- On snapshot `Exception`, emit per-slot `Skip` + `DroppedItemRecord` and one `AffixSlotLinkRecord(WRITE_FAILED)` naming the source slot GUID set (membership left unchanged).

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue780_msa_slotsrc_snapshot_reporting.py \
  tests/unit/test_issue130_overwrite_slotsrc_guard.py -q
```

**Verdict: GO** — refs **#780**, **#130**, **#138**.