# Issue #731 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bug without an in-flight PR. Open labeled bugs (**#319**, **#456**) are fixed-on-main or environment-only; exec-skips slices **#577–#729** all have open `cursor/issue-*` PRs. Filed and fixed **#731** (P2) — stacked duplicate drop-helper definitions in `Lib/owned.py` regressed closed **#452** Preview plan-drop routing when callers pass throwaway `dropped=[]`.

## Diagnosis

Parallel merges left multiple copies of `_report_owned_plan_drop` / `_skip_category_for_owned_plan` (and related Move helpers). Python binds the last copy, whose `if dropped is not None` guard runs before `context._exec_skips`, so harnesses wiring only `extra_skips` lose Preview cyclic-plan reports again.

## Resolution

- Collapse to one canonical helper per symbol.
- Restore **#452** precedence on `_report_owned_plan_drop`: `context._dropped` → `context._exec_skips` → local list.
- Align Move helpers with the already-reviewed **#725** / **#727** / **#729** precedence (no behavior change vs those slices once merged).

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue731_owned_plan_throwaway_drop_exec_skips.py \
  tests/unit/test_issue452_plan_owned_cyclic_exec_skips.py -q
```

**Verdict: GO** — closes **#731**; refs **#138**, **#452**.