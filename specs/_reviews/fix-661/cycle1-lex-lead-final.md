# Fix #661 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

No open P0/P1 bug without an open PR (#22/#305 human; **#138** train **#623–#659** on open **#624–#660**). Self-filed **#661** (P2, **#138** never-silent): when `adhoc_compound_rules_execute_action` cannot find a planned rule GUID in the source project, it raised `RuntimeError` instead of appending `Skip(DEPENDENCY_UNRESOLVED)` to `context._exec_skips`, so exec-skips-only harnesses could not measure the failure on `GrammarCategory.ADHOC_COMPOUND_RULES`.

## Resolution

- Mirror #659: on missing source object, append `Skip(DEPENDENCY_UNRESOLVED)` when `_exec_skips` is wired; return `ActionOutcome.skipped` with `recorded=True`; defer `SIL.LCModel` / residue imports until after the source lookup.
- Update `test_rules_missing_ref.py` P2-B expectation (skip, not raise).
- Unit test: `tests/unit/test_issue661_adhoc_compound_rules_source_exec_skips.py`

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue661_adhoc_compound_rules_source_exec_skips.py tests/unit/test_rules_missing_ref.py::test_p2b_execute_action_skips_on_missing_source_guid -q
```

**Verdict: GO** — Fixes #661 (part of #138 never-silent batch).