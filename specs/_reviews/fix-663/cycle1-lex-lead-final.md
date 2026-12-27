# Fix #663 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

No open P0/P1 bug without an open PR (#22/#305 human; **#138** train **#623–#661** on open **#624–#662**). Self-filed **#663** (P2, **#138** never-silent): when a source adhoc/compound rule’s LCM subclass is not one of the five supported types, `_rule_subclass_info` / the execute `else` arm raised `RuntimeError` instead of appending `Skip(DEPENDENCY_UNRESOLVED)` to `context._exec_skips`.

## Resolution

- Add `_skip_adhoc_unsupported_subclass` (same category / reason contract as **#661**).
- Catch `RuntimeError` from `_rule_subclass_info`; replace the defensive `else` `raise` with the same skip helper.
- Defer `SIL.LCModel` imports until after subclass dispatch succeeds (offline unit test without pythonnet).
- Unit test: `tests/unit/test_issue663_adhoc_unsupported_subclass_exec_skips.py`

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue663_adhoc_unsupported_subclass_exec_skips.py -q
```

**Verdict: GO** — Fixes #663 (part of #138 never-silent batch).