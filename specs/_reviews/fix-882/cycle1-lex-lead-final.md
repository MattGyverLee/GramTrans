# Issue #882 — lex-lead cycle 1 (final)

## Diagnosis

**Issue selection:** No open P0/P1 bugs without an open PR. Labeled P2 bugs #319/#456 are `ready-for-human`. Open PRs cover #878/#880 Contents slices. Self-filed **#882** — `residue.apply_carrier_a` multistring `set_String` without read-back (#132 / #873 sibling).

After the #56 shape fix, the multistring branch still returned **True** whenever `set_String` did not raise, so a silent setter no-op blocked Carrier-B fallback and could lose the import-residue tag without surfacing failure.

## Resolution

- Wrap the multistring `set_String` write in `verified_write` with duck/live read-back (mirrors `reversals._set_reversal_form_alt`).
- On failure: log `WRITE_FAILED` and return **False** so `apply_residue` can fall through to Carrier B.

Unicode `setattr` path unchanged (out of slice scope).

## Verification

- `tests/unit/test_issue882_carrier_a_readback.py` (new, 2 tests)
- `tests/unit/test_residue_carriers.py` regression

**Verdict: GO** — refs #132.