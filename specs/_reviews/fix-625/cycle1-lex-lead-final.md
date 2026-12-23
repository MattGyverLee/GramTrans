# Issue #625 — gram_categories source object exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (**#22**/**#305** human; never-silent **#138** train **#577–#623** on open **#578–#624**).
- **Filed and fixed:** **#625** (P2, **#138** / T033) — `gram_categories_execute_action` skipped when the source POS is absent without appending to `context._exec_skips`, sibling of **#623** (open **#624**).

## Diagnosis

The source scan failure path returned `ActionOutcome.skipped` with default `recorded=False` only. Exec-skips-only harnesses saw no `Skip` on `GRAM_CATEGORIES` for stale planned GUIDs.

## Resolution

- On missing source object, append one `Skip(DEPENDENCY_UNRESOLVED)` on `GrammarCategory.GRAM_CATEGORIES` with detail `source part of speech … not found in the source project`.
- Set `recorded=True` on the skipped outcome when `_exec_skips` is wired.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue625_gram_categories_source_exec_skips.py -q
```

**Verdict: GO** — closes **#625**; refs **#138**, **#623**, **#85**.