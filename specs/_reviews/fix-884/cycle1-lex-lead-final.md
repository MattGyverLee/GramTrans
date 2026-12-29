# Issue #884 — lex-lead cycle 1 (final)

## Diagnosis

**Issue selection:** No open P0/P1 bugs without an open PR. Labeled P2 bugs #319/#456 are `ready-for-human`. Open PRs cover #878/#880/#882 multistring/Contents slices. Self-filed **#884** — `residue.apply_carrier_b` `Description.set_String` without read-back (#132 / #882 sibling).

`apply_carrier_b` returned **True** whenever `set_String` did not raise, so a silent setter no-op bypassed ImportResidue reporting in exec-skips-only harnesses (#607 pattern catches exceptions only).

## Resolution

- Wrap the `set_String` append in `verified_write` with duck/live read-back.
- On failure: log `WRITE_FAILED` and raise `RuntimeError` so dual-sink callers record `ImportResidue` losses.

## Verification

- `tests/unit/test_issue884_carrier_b_readback.py` (new)
- `tests/unit/test_residue_carriers.py` regression

**Verdict: GO** — refs #132.