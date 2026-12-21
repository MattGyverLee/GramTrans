# fix-529 reversal plan WS exec_skips — lex-lead cycle 1

## Issue selection

No open **P0/P1** bugs lack a dedicated open PR (**#22** epic; **#305** ready-for-human;
**#318** on open **#343**). Filed and fixed new **#529** (P2, **#138** never-silent slice).

## Diagnosis

Preview `plan_reversals` and `_gate_form_alts` reported index- and alt-level writing-system
losses only via the per-call `dropped` list. Move-side reversal paths on the **#521–#527**
stack already route through `_report_reversal_drop`; Preview WS gating was the remaining
gap in the same module for harnesses that wire `context._exec_skips` without `dropped`.

## Resolution

- Thread optional `ctx` into `_gate_form_alts`; route alt WS misses through
  `_report_reversal_drop`.
- Route whole-index WS skips in `plan_reversals` through the same helper.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue529_reversal_plan_exec_skips.py -q
```

Host-free only; behaviour when `dropped` is wired is unchanged (regression in tests).

## Verdict

**GO**