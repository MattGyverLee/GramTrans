# Issue #677 — inflection_classes Create exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (**#22**/**#305** human; never-silent **#138** train through **#675** on open **#676**).
- **Filed and fixed:** **#677** (P2, **#138**) — `inflection_classes_execute_action` re-raised `IMoInflClassFactory.Create` failures; sibling of **#627** (missing source, open PR chain) and **#611** / **#593** (sync/Carrier B, open PR chain).

## Diagnosis

A failed inflection-class create aborted via `RuntimeError` into `transfer.execute`'s swallowed-exception path. Exec-skips-only harnesses recorded `LeafExecutionFailure` but no category `Skip` on `INFLECTION_CLASSES`.

## Resolution

- On `Create` or `_safe_add_to_owner` failure: optional `DroppedItemRecord` when `_dropped` is wired; `Skip(DEPENDENCY_UNRESOLVED)` when `_exec_skips` is wired; `ActionOutcome.skipped(..., recorded=True)` when either sink is wired.
- Do not run `ApplySyncableProperties` or `apply_carrier_b` after a failed create.
- When neither sink is wired, preserve fail-loud re-raise (#48 error-text contract).

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue677_inflection_classes_create_exec_skips.py tests/unit/test_issue48_create_guid_errors.py -q
```

**Verdict: GO** — closes **#677**; refs **#138**, **#627**.