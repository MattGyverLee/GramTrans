# Fix #653 — lex-lead cycle 1 (final)

## Diagnosis

No open P0/P1 without an open PR (#22/#305 human; **#138** train through **#651** on open **#578–#652**). Self-filed **#653**: when `strata_execute_action` cannot find a planned stratum GUID in the source project, it returned `ActionOutcome.skipped` with default `recorded=False` and did not append to `context._exec_skips`, so exec-skips-only harnesses saw no `Skip` on `GrammarCategory.STRATA`.

## Resolution

- Mirror #651/#649: on missing source object, append `Skip(DEPENDENCY_UNRESOLVED)` when `_exec_skips` is wired; set `recorded=True`; defer `SIL.LCModel` import until after the source lookup.
- Unit test: `tests/unit/test_issue653_strata_source_exec_skips.py`

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue653_strata_source_exec_skips.py -q
```

**Verdict: GO** — refs #653 (part of #138 never-silent batch).