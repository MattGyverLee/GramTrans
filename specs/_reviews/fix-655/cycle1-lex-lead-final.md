# Fix #655 — lex-lead cycle 1 (final)

## Diagnosis

No open P0/P1 without an open PR (#22/#305 human; **#138** train through **#653** on open **#578–#654**). Self-filed **#655**: when `semantic_domains_execute_action` cannot find a planned semantic-domain GUID in the source project, it returned `ActionOutcome.skipped` with default `recorded=False` and did not append to `context._exec_skips`, so exec-skips-only harnesses saw no `Skip` on `GrammarCategory.SEMANTIC_DOMAINS`.

## Resolution

- Mirror #651/#653: on missing source object, append `Skip(DEPENDENCY_UNRESOLVED)` when `_exec_skips` is wired; set `recorded=True`; defer `SIL.LCModel` / `System` imports until after the source lookup.
- Unit test: `tests/unit/test_issue655_semantic_domains_source_exec_skips.py`

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue655_semantic_domains_source_exec_skips.py -q
```

**Verdict: GO** — refs #655 (part of #138 never-silent batch).