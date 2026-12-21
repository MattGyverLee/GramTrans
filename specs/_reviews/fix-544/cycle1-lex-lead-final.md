# Issue #544 — compound LinkerOA exec_skips sink — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bugs lack a dedicated open PR (#22/#305 epics; #318 on **#343**). Selected newly filed **#544** (P2, `#138` never-silent slice, sibling to **#542** in `_wire_compound_msas`).

## Diagnosis

When the source compound rule names `LinkerOA` but the linker allomorph GUID is absent from the target allomorph walk, `_wire_compound_msas` left the field unwired with no `DroppedItemRecord` and no `Skip` on `context._exec_skips` — the same Preview-vs-Move visibility gap **#138** documents for other adhoc-compound paths.

## Resolution

- On unresolved linker lookup, route through `_report_adhoc_drop` (dual sink from **#418**, already on the **#542** stack).
- On assign failure after a successful lookup, reuse `_report_owned_msa_failure` for consistent reporting.
- Tests: `tests/unit/test_issue544_compound_linker_exec_skips.py`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue544_compound_linker_exec_skips.py -q
```

**NOT live-verified** (host-free unit tests only).

**Verdict: GO** — closes #544.