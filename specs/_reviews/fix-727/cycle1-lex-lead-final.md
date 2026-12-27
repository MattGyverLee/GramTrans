# Issue #727 — owned append throwaway `dropped=[]` exec_skips sink — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bug without an open PR (#22 epic; #305 human-only; **#711**–**#725** on open **#712**–**#726**). Filed and fixed **P2** **#727** — **#138** visibility gap when `_append_owned_drop` / `_append_owned_report` / `_append_msenv_drop` preferred throwaway `dropped=[]` over `context._exec_skips` on the owned walk path (**#408** / **#444** tests used `dropped=None`).

## Diagnosis

Entry closure substitutes `dropped=[]` when `context._dropped` is unset. Owned-walk reporters checked `if dropped is not None` first, so exec-skips-only harnesses never saw collection write failures, translation reconciliation losses, or MsEnv write failures. Sub-sense categories/pictures import reporters called `_append_dropped` directly with the same effect.

## Resolution

- Reorder sinks on `_append_owned_drop`, `_append_owned_report`, and `_append_msenv_drop` to match **#725**: `context._dropped` → `context._exec_skips` → local `dropped`.
- Route `_report_subsense_categories_import_failed` / `_report_subsense_pictures_import_failed` through `_append_owned_drop` with `ctx`.
- Deduplicate stacked duplicate helper definitions left on `main` from unmerged slices.
- `_report_owned_plan_drop`: same precedence fix for Preview owned walk.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue727_owned_throwaway_drop_exec_skips.py \
  tests/unit/test_issue408_owned_exec_skips.py \
  tests/unit/test_issue444_example_translation_exec_skips.py \
  tests/unit/test_issue406_msenv_exec_skips.py \
  tests/unit/test_issue350_subsense_categories_import.py -q
```

**Verdict: GO** — closes #727.