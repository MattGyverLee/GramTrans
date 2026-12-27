# Fix #649 — lex-lead cycle 1 (final)

## Diagnosis

No open P0/P1 without an open PR (#22/#305 human; **#138** train through **#647** on open **#578–#648**). Self-filed **#649**: when `natural_classes_execute_action` cannot find a planned natural class GUID in the source project, it returned `ActionOutcome.skipped` with default `recorded=False` and did not append to `context._exec_skips`, so exec-skips-only harnesses saw no `Skip` on `NATURAL_CLASSES`.

## Resolution

- Mirror #643/#647: on missing source object, append `Skip(DEPENDENCY_UNRESOLVED)` when `_exec_skips` is wired; set `recorded=True`; defer `SIL.LCModel` import until after the source lookup.
- Unit test: `tests/unit/test_issue649_natural_classes_source_exec_skips.py`

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue649_natural_classes_source_exec_skips.py -q
```

**Verdict: GO** — refs #649 (part of #138 never-silent batch).