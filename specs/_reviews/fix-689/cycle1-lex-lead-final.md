# Issue #689 — ph_environment shell create exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (**#22**/**#305** human; never-silent **#138** train through **#687** on open **#688**).
- **Filed and fixed:** **#689** (P2, **#138**) — `ph_environment_execute_action` raised from `_create_with_guid` without appending to `context._exec_skips`, sibling of **#687** (phoneme shell create, open **#688**).

## Diagnosis

A failed phonological-environment shell create aborted via `RuntimeError` into `transfer.execute`'s swallowed-exception path. Exec-skips-only harnesses recorded `LeafExecutionFailure` but no category `Skip` on `PH_ENVIRONMENT`.

## Resolution

- Wrap `_create_with_guid` in `try`/`except RuntimeError`.
- On failure: optional `DroppedItemRecord` when `_dropped` is wired; `Skip(DEPENDENCY_UNRESOLVED)` when `_exec_skips` is wired; `ActionOutcome.skipped(..., recorded=True)` when either sink is wired.
- Do not run Environments sync or Carrier B after a failed create.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue689_ph_environment_create_exec_skips.py -q
```

**Verdict: GO** — closes **#689**; refs **#138**, **#687**.