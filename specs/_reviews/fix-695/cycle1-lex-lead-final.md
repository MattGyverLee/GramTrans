# Issue #695 — phon_feat_types Create exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (**#22**/**#305** human; never-silent **#138** train through **#693** on open **#694**).
- **Filed and fixed:** **#695** (P2, **#138**) — `phon_feat_types_execute_action` returned `ActionOutcome.failed` on factory `Create` / `_safe_add_to_owner` failure without sinking to `_exec_skips`; sibling **#641** (missing source, open **#642**).

## Diagnosis

Phonological struct-type shell create failures did not append a category `Skip` on `PHON_FEAT_TYPES` when only `context._exec_skips` was wired — exec-skips-only harnesses saw a failed leaf without measured skip.

## Resolution

- On `Create` / `_safe_add_to_owner` failure: optional `DroppedItemRecord` when `_dropped` is wired; `Skip(DEPENDENCY_UNRESOLVED)` when `_exec_skips` is wired; `ActionOutcome.skipped(..., recorded=True)` when either sink is wired.
- Do not copy multistrings, wire `FeaturesRS`, or run Carrier B after a failed create.
- When neither sink is wired, preserve existing `ActionOutcome.failed` behavior.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue695_phon_feat_types_create_exec_skips.py -q
```

**Verdict: GO** — closes **#695**; refs **#138**, **#641**.