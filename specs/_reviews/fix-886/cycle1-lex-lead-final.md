# Issue #886 — lex-lead cycle 1 (final)

## Diagnosis

**Issue selection:** No open P0/P1 bugs without an open PR. Labeled P2 bugs #319/#456 are `ready-for-human`. Open PRs cover #878/#880/#882/#884 multistring/Contents/residue-carrier slices. Self-filed **#886** — `residue.restore_residue_history` `Description.set_String` without read-back (#132 / #884 follow-up).

`restore_residue_history` returned normally whenever `set_String` did not raise, so a silent setter no-op dropped per-object tag history after UPDATE (#87) while the transfer continued.

## Resolution

- Wrap the `set_String` write in `verified_write` with duck/live read-back.
- On failure: log `WRITE_FAILED` and raise `RuntimeError` so `_execute_update_semantic`'s existing handler surfaces the loss.

## Verification

- `tests/unit/test_issue886_restore_residue_history_readback.py` (new)
- `tests/unit/test_issue87_residue_idempotent.py` regression

**Verdict: GO** — refs #132.