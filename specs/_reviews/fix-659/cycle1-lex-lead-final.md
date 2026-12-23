# Fix #659 — lex-lead cycle 1 (final)

## Diagnosis

No open P0/P1 without an open PR (#22/#305 human; **#138** train **#623–#657** on open **#624–#658**). Self-filed **#659**: when `complex_form_types_execute_action` cannot find a planned complex-form-type GUID in the source project, it returned `ActionOutcome.skipped` with default `recorded=False` and did not append to `context._exec_skips`, so exec-skips-only harnesses saw no `Skip` on `GrammarCategory.COMPLEX_FORM_TYPES`.

## Resolution

- Mirror #655/#657: on missing source object, append `Skip(DEPENDENCY_UNRESOLVED)` when `_exec_skips` is wired; set `recorded=True`; defer `SIL.LCModel` / `System` imports until after the source lookup.
- Unit test: `tests/unit/test_issue659_complex_form_types_source_exec_skips.py`

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue659_complex_form_types_source_exec_skips.py -q
```

**Verdict: GO** — Fixes #659 (part of #138 never-silent batch).