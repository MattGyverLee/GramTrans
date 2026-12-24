# Issue #669 — gram_categories Create exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (**#22**/**#305** human; never-silent **#138** train through **#667** on open **#578–#668**).
- **Filed and fixed:** **#669** (P2, **#138**) — `gram_categories_execute_action` re-raised `IPartOfSpeechFactory.Create` failures as `RuntimeError`, sibling of **#625** (missing source, open **#626**).

## Diagnosis

A failed POS create aborted via `RuntimeError` into `transfer.execute`'s swallowed-exception path. Exec-skips-only harnesses recorded `LeafExecutionFailure` but no category `Skip` on `GRAM_CATEGORIES` / `POS`.

## Resolution

- On `Create` failure (sub-POS or top-level overload): optional `DroppedItemRecord` when `_dropped` is wired; `Skip(DEPENDENCY_UNRESOLVED)` when `_exec_skips` is wired; `ActionOutcome.skipped(..., recorded=True)` when either sink is wired.
- Do not run `ApplySyncableProperties` or `apply_carrier_b` after a failed create.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue669_gram_categories_create_exec_skips.py -q
```

**Verdict: GO** — closes **#669**; refs **#138**, **#625**.