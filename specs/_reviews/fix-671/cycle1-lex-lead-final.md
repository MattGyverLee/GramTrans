# Issue #671 — adhoc rule shell create exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22/#305 human-scale; **#138** train **#661–#669** on open **#662–#670**).
- **Filed and fixed:** **#671** (P2, **#138** never-silent) — `adhoc_compound_rules_execute_action` propagated `_create_with_guid` failures as `RuntimeError` instead of sinking to `exec_skips` / `_dropped`. Follows **#667** phon-rule shell create slice.

## Diagnosis

Exec-skips-only harnesses could not record an adhoc/compound rule leaf refusal when shell create failed; `transfer.execute` swallowed the exception into `LeafExecutionFailure` with no `Skip` on `ADHOC_COMPOUND_RULES`.

## Resolution

- Wrap `_create_with_guid` in `adhoc_compound_rules_execute_action`.
- On `RuntimeError`: append `DroppedItemRecord` and/or `Skip(DEPENDENCY_UNRESOLVED)`; return `ActionOutcome.skipped(recorded=True)` without sync or reference wiring.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue671_adhoc_rule_create_exec_skips.py -q
```

**Verdict: GO** — closes **#671**; refs **#138**, **#667**.