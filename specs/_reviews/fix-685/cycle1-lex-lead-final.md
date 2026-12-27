# Issue #685 — natural class shell create exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (**#22**/**#305** human; never-silent **#138** train through **#683** on open **#684**).
- **Filed and fixed:** **#685** (P2, **#138**) — `natural_classes_execute_action` raised from `_create_with_guid` without appending to `context._exec_skips`, sibling of **#667** (phon rule shell create, open **#668**).

## Diagnosis

A failed natural-class shell create aborted via `RuntimeError` into `transfer.execute`'s swallowed-exception path. Exec-skips-only harnesses recorded `LeafExecutionFailure` but no category `Skip` on `NATURAL_CLASSES`.

## Resolution

- Wrap `_create_with_guid` in `try`/`except RuntimeError`.
- On failure: optional `DroppedItemRecord` when `_dropped` is wired; `Skip(DEPENDENCY_UNRESOLVED)` when `_exec_skips` is wired; `ActionOutcome.skipped(..., recorded=True)` when either sink is wired.
- Do not run sync/apply/carrier B or PhNCFeatures guard bookkeeping after a failed create.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue685_natural_class_create_exec_skips.py -q
```

**Verdict: GO** — closes **#685**; refs **#138**, **#667**.