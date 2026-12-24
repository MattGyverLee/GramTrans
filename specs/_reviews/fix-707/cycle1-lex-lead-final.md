# Issue #707 — affix_templates create exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22/#305 human-scale; **#138** train through **#705** on open **#706**).
- **Filed and fixed:** **#707** (P2, **#138** never-silent) — `affix_templates_execute_action` re-raised `IMoInflAffixTemplateFactory.Create` / `_safe_add_to_owner` failures; **#631** (open **#632**) covers missing source only; **#705** (open **#706**) is the parallel create sink on affix slots.

## Diagnosis

Owned-child affix-template writes use `factory.Create(Guid)` + `_safe_add_to_owner`. On failure the handler raised through `transfer.execute`, so exec-skips-only harnesses saw `LeafExecutionFailure` without a `GrammarCategory.AFFIX_TEMPLATES` skip.

## Resolution

- Local `_outcome_tpl_create_failed` sinks Create/Add failures to `_exec_skips` / `_dropped` with `ActionOutcome.skipped(..., recorded=True)`.
- Skip MorphRules sync, slot wiring, and Carrier B when create/add fails.
- Preserve fail-loud re-raise when neither sink is wired (#48).

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue707_affix_templates_create_exec_skips.py -q
```

**Verdict: GO** — closes **#707**; refs **#138**, **#631**, **#705**.