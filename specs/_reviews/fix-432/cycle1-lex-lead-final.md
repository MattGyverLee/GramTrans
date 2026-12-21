# Issue #432 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bugs lack a dedicated open PR with unfixed code on `main` (**#318**/**#307** on open **#343**; **#22** epic; **#305** human-only; **#378**–**#430** slices on open **#379**–**#431**). Filed and fixed new **P2** **#432** — **#132** / **#138** exec_skips sink for sense-list `.Add()` failures.

## Diagnosis

`_report_sense_list_add_failure` (issue **#132**) always appended to the `dropped` list argument. `_walk_lex_entry_closure` substitutes a throwaway `dropped=[]` when `context._dropped` is unset, so harnesses wiring only `context._exec_skips` lost Add failures while LINK decisions still looked successful — same visibility gap as **#404** / **#430**.

## Resolution

- Teach `_report_sense_list_add_failure` to prefer `context._dropped`, then `context._exec_skips` (`Skip(DEPENDENCY_UNRESOLVED)` with `context._closure_category`), then the explicit `dropped` argument (unit tests).
- Thread optional `context` through `_resolve_sense_appendixes` / `_resolve_sense_thesaurus_items` Move paths (`_walk_lex_entry_closure`, `owned` sub-sense write).

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue432_sense_list_exec_skips.py \
  tests/unit/test_issue132_sense_list_add_swallow.py -q
```

**NOT live-verified** (host-free unit tests only).

**Verdict: GO** — closes #432; refs #132, #138.