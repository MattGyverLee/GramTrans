# fix-416 custom-field exec_skips sink — lex-lead cycle 1 (final)

## Diagnosis

**Issue selection:** No open **P0/P1** bugs lack a dedicated open PR with unfixed code on `main` (#318/#307 on open **#343**; **#22** epic; **#305** human-only). Selected **#416** (P2, **#138** / **#306** never-silent slice) — custom-field value fills report only through `categories._append_dropped_once(dropped, ...)`, so harnesses that wire `context._exec_skips` but not the per-run `dropped` list lose those rows from `RunReport.extra_skips`.

## Resolution

- `_report_custom_field_drop` and `_skip_category_for_custom` — drop list when wired, else `Skip(DEPENDENCY_UNRESOLVED)` on `ctx._exec_skips`.
- Thread optional `ctx` through `ValueFiller.fill` and the module-level `fill()` wrapper.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue416_custom_exec_skips.py tests/unit/test_issue306_custom_values.py -q
```

**Verdict: GO** — refs **#416** / **#138**.