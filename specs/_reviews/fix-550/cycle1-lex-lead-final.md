# Issue #550 — compound HeadLast never-silent — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bugs lack a dedicated open PR (#22/#305 epics; #318 on **#343**). Selected newly filed **#550** (P2, `#138` never-silent slice on compound T010 after **#548**).

`_wire_compound_msas` copied `HeadLast` inside `try/except (AttributeError, TypeError): pass`. When the source or target rejected the assignment, harnesses wiring `context._exec_skips` without `dropped` missed that the boolean was not reproduced.

## Resolution

- On HeadLast copy failure, call `_report_adhoc_drop` with `field_name=HeadLast` (dual sink from **#418** / **#542**).
- Tests: `tests/unit/test_issue550_compound_headlast_exec_skips.py`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue550_compound_headlast_exec_skips.py \
  tests/unit/test_issue548_compound_msa_guid_exec_skips.py -q
```

**NOT live-verified** (host-free unit tests only).

**Verdict: GO** — refs #550.