# Fix #657 — lex-lead cycle 1 (final)

## Diagnosis

No open P0/P1 without an open PR (#22/#305 human; **#138** train **#623–#655** on open **#624–#656**). Self-filed **#657**: when `variant_types_execute_action` cannot find a planned variant-type GUID in the source project, it returned `ActionOutcome.skipped` with default `recorded=False` and did not append to `context._exec_skips`, so exec-skips-only harnesses saw no `Skip` on `GrammarCategory.VARIANT_TYPES`.

## Resolution

- Mirror #655/#651: on missing source object, append `Skip(DEPENDENCY_UNRESOLVED)` when `_exec_skips` is wired; set `recorded=True`; defer `SIL.LCModel` / `System` imports until after the source lookup.
- Unit test: `tests/unit/test_issue657_variant_types_source_exec_skips.py`

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue657_variant_types_source_exec_skips.py -q
```

**Verdict: GO** — refs #657 (part of #138 never-silent batch).