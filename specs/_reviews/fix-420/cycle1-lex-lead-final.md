# fix-420 adhoc group MembersOC exec_skips sink — lex-lead cycle 1 (final)

## Diagnosis

**Issue selection:** No open **P0/P1** bugs lack a dedicated open PR with unfixed code on `main` (#318/#307 on open **#343**; **#22** epic; **#305** human-only). Selected **#420** (P2, **#138** / **#132** never-silent slice) — `MoAdhocProhibGr` `MembersOC` re-parent failures reported only through `_append_dropped_once(dropped, ...)`, so harnesses that wire `context._exec_skips` but not `context._dropped` lose those rows from `RunReport.extra_skips`. Sibling **#418** covers other adhoc wiring paths on open **#419**.

## Resolution

- Add `_report_adhoc_drop` — drop list when wired, else `Skip(DEPENDENCY_UNRESOLVED)` on `ctx._exec_skips` with `GrammarCategory.ADHOC_COMPOUND_RULES`.
- Route the group re-parent `except` block through it; pass `ctx=context` from `adhoc_compound_rules_execute_action`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue420_adhoc_group_exec_skips.py -q
```

**Verdict: GO** — refs **#420** / **#138**.>>>>>>> train
