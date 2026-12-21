# Issue #542 — compound owned MSA exec_skips sink — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bugs lack a dedicated open PR (#22/#305 epics; #318 on **#343**). Selected newly filed **#542** (P2, `#138` never-silent slice, sibling to **#418**/**#420** adhoc compound wiring).

## Diagnosis

`_wire_compound_msas` (MoEndoCompound / MoExoCompound T010) wrapped owned `IMoStemMsa` slot creation in bare `except Exception: pass`. Harnesses that wire `context._exec_skips` but omit the per-run `dropped` list therefore missed owned-MSA failures on `RunReport.extra_skips` even though the compound rule shell was created.

## Resolution

- Thread `dropped`, `context`, and `rule_guid` into `_wire_compound_msas`.
- Route owned-MSA slot failures through `_report_adhoc_drop` (dual sink from **#418**).
- Tests: `tests/unit/test_issue542_compound_msa_exec_skips.py`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue542_compound_msa_exec_skips.py -q
```

**NOT live-verified** (host-free unit tests only).

**Verdict: GO** — closes #542.