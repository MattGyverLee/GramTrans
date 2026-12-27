# Issue #697 — feature_struct_types Create exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (**#22**/**#305** human; never-silent **#138** train through **#695** on open **#696**).
- **Filed and fixed:** **#697** (P2, **#138**) — `feature_struct_types_execute_action` returned `ActionOutcome.failed` on factory `Create` / `_safe_add_to_owner` failure without sinking to `_exec_skips`; sibling **#639** (missing source, open **#640**) and **#695** (phon create, open **#696**).

## Diagnosis

Morphology struct-type shell create failures did not append a category `Skip` on `FEATURE_STRUCT_TYPES` when only `context._exec_skips` was wired — exec-skips-only harnesses saw a failed leaf without measured skip.

## Resolution

- On `Create` / `_safe_add_to_owner` failure: optional `DroppedItemRecord` when `_dropped` is wired; `Skip(DEPENDENCY_UNRESOLVED)` when `_exec_skips` is wired; `ActionOutcome.skipped(..., recorded=True)` when either sink is wired.
- Do not copy multistrings, wire `FeaturesRS`, or run Carrier B after a failed create.
- When neither sink is wired, preserve existing `ActionOutcome.failed` behavior.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue697_feature_struct_types_create_exec_skips.py -q
```

**Verdict: GO** — closes **#697**; refs **#138**, **#639**, **#695**.