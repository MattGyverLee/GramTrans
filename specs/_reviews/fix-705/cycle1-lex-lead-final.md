# Issue #705 — slots create exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22/#305 human-scale; **#138** train through **#703** on open **#704**).
- **Filed and fixed:** **#705** (P2, **#138** never-silent) — `slots_execute_action` re-raised `IMoInflAffixSlotFactory.Create` / `_safe_add_to_owner` failures; **#629** (open **#630**) covers missing source only; **#677** (open **#678**) is the parallel create sink on inflection classes.

## Diagnosis

Owned-child slot writes use `factory.Create(Guid)` + `_safe_add_to_owner`. On failure the handler raised through `transfer.execute`, so exec-skips-only harnesses saw `LeafExecutionFailure` without a `GrammarCategory.SLOTS` skip.

## Resolution

- Local `_outcome_slot_create_failed` sinks Create/Add failures to `_exec_skips` / `_dropped` with `ActionOutcome.skipped(..., recorded=True)`.
- Preserve fail-loud re-raise when neither sink is wired (#48).

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue705_slots_create_exec_skips.py -q
```

**Verdict: GO** — closes **#705**; refs **#138**, **#629**, **#677**.