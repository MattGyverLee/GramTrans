# fix-418 adhoc compound exec_skips sink — lex-lead cycle 1 (final)

## Diagnosis

**Issue selection:** No open **P0/P1** bugs lack a dedicated open PR with unfixed code on `main` (#318/#307 on open **#343**; **#22** epic; **#305** human-only). Selected **#418** (P2, **#138** / **#132** never-silent slice) — adhoc/compound rule wiring reports only through `_append_dropped_once(dropped, ...)`, so harnesses that wire `context._exec_skips` but not the per-run `dropped` list lose those rows from `RunReport.extra_skips`.

## Resolution

- `_report_adhoc_drop` — drop list when wired, else `Skip(DEPENDENCY_UNRESOLVED)` on `ctx._exec_skips` with `GrammarCategory.ADHOC_COMPOUND_RULES`.
- Route `_report_adhoc_unresolved_member`, `_try_wire_adhoc_first_ra`, and `_try_add_adhoc_rest_rs_member` through it; thread `ctx=context` from `adhoc_compound_rules_execute_action`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue418_adhoc_exec_skips.py tests/unit/test_issue132_adhoc_unresolved_ref.py tests/unit/test_issue132_adhoc_first_ra_add.py tests/unit/test_issue132_adhoc_rest_rs_add.py -q
```

**Verdict: GO** — refs **#418** / **#138**.