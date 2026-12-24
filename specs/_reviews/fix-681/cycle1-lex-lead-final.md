# Issue #681 — complex_form_types Create exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (**#22**/**#305** human; never-silent **#138** train through **#679** on open **#680**).
- **Filed and fixed:** **#681** (P2, **#138**) — `complex_form_types_execute_action` re-raised entry-type factory `Create(Guid)` failures; sibling of **#659** (missing source, open PR chain) and **#603** (Carrier B, open PR chain).

## Diagnosis

A failed complex-form-type create aborted via `RuntimeError` into `transfer.execute`'s swallowed-exception path. Exec-skips-only harnesses recorded `LeafExecutionFailure` but no category `Skip` on `COMPLEX_FORM_TYPES`.

## Resolution

- On `Create` or `_safe_add_to_owner` failure: optional `DroppedItemRecord` when `_dropped` is wired; `Skip(DEPENDENCY_UNRESOLVED)` when `_exec_skips` is wired; `ActionOutcome.skipped(..., recorded=True)` when either sink is wired.
- Do not run multistring copy, gloss copy, or `apply_carrier_b` after a failed create.
- When neither sink is wired, preserve fail-loud re-raise (#48 error-text contract).

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue681_complex_form_types_create_exec_skips.py tests/unit/test_issue48_create_guid_errors.py tests/unit/test_038_t123_entry_type_factory_choice.py -q
```

**Verdict: GO** — closes **#681**; refs **#138**, **#659**.