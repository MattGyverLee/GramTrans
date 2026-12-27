# Issue #675 — stem_names Create exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (**#22**/**#305** human; never-silent **#138** train through **#673** on open **#578–#674**).
- **Filed and fixed:** **#675** (P2, **#138**) — `stem_names_execute_action` re-raised `IMoStemNameFactory.Create` failures, sibling of **#623** (missing source, open **#624**) and **#599** (owner POS unresolved, open **#600**).

## Diagnosis

A failed stem-name create aborted via `RuntimeError` into `transfer.execute`'s swallowed-exception path. Exec-skips-only harnesses recorded `LeafExecutionFailure` but no category `Skip` on `STEM_NAMES`.

## Resolution

- On `Create` or `_safe_add_to_owner` failure: optional `DroppedItemRecord` when `_dropped` is wired; `Skip(DEPENDENCY_UNRESOLVED)` when `_exec_skips` is wired; `ActionOutcome.skipped(..., recorded=True)` when either sink is wired.
- Do not run multistring copy or `apply_carrier_b` after a failed create.
- When neither sink is wired, preserve fail-loud re-raise (#48 error-text contract).

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue675_stem_names_create_exec_skips.py tests/unit/test_issue48_create_guid_errors.py -q
```

**Verdict: GO** — closes **#675**; refs **#138**, **#623**, **#599**.