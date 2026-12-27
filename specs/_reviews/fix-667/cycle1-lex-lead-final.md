# Issue #667 — phon rule shell create exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (**#22**/**#305** human; never-silent **#138** train through **#665** on open **#578–#666**).
- **Filed and fixed:** **#667** (P2, **#138**) — `phonological_rules_execute_action` raised from `_create_with_guid` without appending to `context._exec_skips`, sibling of **#665** (ADD-path preflight, open **#666**).

## Diagnosis

After issue #47 preflight (when applicable), a failed rule-shell create aborted via `RuntimeError` into `transfer.execute`'s swallowed-exception path. Exec-skips-only harnesses recorded `LeafExecutionFailure` but no category `Skip` on `PHONOLOGICAL_RULES`.

## Resolution

- Wrap `_create_with_guid` in `try`/`except RuntimeError`.
- On failure: optional `DroppedItemRecord` when `_dropped` is wired; `Skip(DEPENDENCY_UNRESOLVED)` when `_exec_skips` is wired; `ActionOutcome.skipped(..., recorded=True)` when either sink is wired.
- Do not invoke `_phon_rule_apply_body` after a failed create.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue667_phon_rule_create_exec_skips.py -q
```

**Verdict: GO** — closes **#667**; refs **#138**, **#665**, **#47**.