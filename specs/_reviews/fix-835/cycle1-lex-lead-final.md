# Issue #835 — create-time adhoc First*RA read-back — lex-lead cycle 1 (final)

**Verdict: GO**

## Issue selection

No open **P0/P1** bug without an open PR (#22, #305 human-only; #833 has PR #834). Filed and fixing **#835** — `_try_wire_adhoc_first_ra` create-time head RA wiring counted success without post-assign GUID read-back (#827 fixed the same silent no-op only on the #134 late repair pass).

## Diagnosis

The shared helper returned `True` after `setattr` when the setter did not raise, so LCM/pythonnet silent no-ops on `FirstAllomorphRA` / `FirstMorphemeRA` left the prohibition head null with no `DroppedItemRecord` on the create path.

## Resolution

- Read back `getattr(rule, field_name)` after assignment; return `True` only when the wired GUID matches the resolved member.
- On failure, `_report_adhoc_drop` / exec_skips with `WRITE_FAILED` detail (parity with `_try_wire_allomorph_stem_name_ra` / late #827).

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue835_adhoc_create_first_ra_readback.py \
  tests/unit/test_issue132_adhoc_first_ra_add.py \
  tests/unit/test_issue827_adhoc_late_first_ra_readback.py -q
```