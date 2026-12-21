# Issue #548 — compound owned MSA unreadable GUID — lex-lead cycle 1 (final)

## Issue selection

No open **P0** bugs. Open **P1** without a dedicated open PR: **#22** (conflict-mode epic), **#305** (human-scale WS), **#318** (on open **#343**). Selected newly filed **#548** (P2, `#138` never-silent slice on the compound T010 stack after **#542**/**#546**).

## Diagnosis

`_wire_compound_msas` → `_create_owned_msa` returned immediately when `ICmObject(src_msa).Guid` raised `AttributeError`/`TypeError`, even though the source rule had a non-null owned MSA on that slot. No `DroppedItemRecord` and no `Skip` on `context._exec_skips` — harnesses that wire `exec_skips` without `dropped` therefore could not see that the slot was not reproduced.

## Resolution

- On GUID read failure, call `_report_owned_msa_failure` (dual sink via **#418** / **#542**) before returning.
- Tests: `tests/unit/test_issue548_compound_msa_guid_exec_skips.py`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue548_compound_msa_guid_exec_skips.py -q
```

**NOT live-verified** (host-free unit tests only).

**Verdict: GO** — refs #548.