# Issue #687 — phoneme shell create exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (**#22**/**#305** human; never-silent **#138** train through **#685** on open **#686**).
- **Filed and fixed:** **#687** (P2, **#138**) — `phonemes_execute_action` raised from `_create_with_guid` without appending to `context._exec_skips`, sibling of **#685** (natural-class shell create, open **#686**).

## Diagnosis

A failed phoneme shell create aborted via `RuntimeError` into `transfer.execute`'s swallowed-exception path. Exec-skips-only harnesses recorded `LeafExecutionFailure` but no category `Skip` on `PHONEMES`.

## Resolution

- Wrap `_create_with_guid` in `try`/`except RuntimeError`.
- On failure: optional `DroppedItemRecord` when `_dropped` is wired; `Skip(DEPENDENCY_UNRESOLVED)` when `_exec_skips` is wired; `ActionOutcome.skipped(..., recorded=True)` when either sink is wired.
- Do not run sync, Carrier B, or phoneme-code tail wiring after a failed create.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue687_phoneme_create_exec_skips.py -q
```

**Verdict: GO** — closes **#687**; refs **#138**, **#685**.