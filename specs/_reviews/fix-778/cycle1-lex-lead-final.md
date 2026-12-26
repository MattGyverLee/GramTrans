# Issue #778 — example translation exec_skips throwaway dropped — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22/#305 human-scale; **#138** train **#715–#777** on open PRs).
- **Filed and fixed:** **#778** (P2, **#138** never-silent) — closed **#444** routed example-translation reconciliation through `_append_owned_report` only when `dropped is None`; closure still passes throwaway `dropped=[]` when `context._dropped` is unset (**#434** pattern).

## Diagnosis

`_append_owned_report` checked the closure-local `dropped` list before `context._exec_skips`. Exec-skips-only harnesses therefore recorded untyped / not-copied example translations on a discarded list with no `Skip`.

## Resolution

Reorder sinks to `context._dropped` → `context._exec_skips` → local `dropped`, matching `_report_entry_closure_create_failure` (**#434**).

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue778_example_translation_throwaway_exec_skips.py \
  tests/unit/test_issue444_example_translation_exec_skips.py -q
```

**Verdict: GO** — closes **#778**; refs **#138**, **#444**, **#434**.