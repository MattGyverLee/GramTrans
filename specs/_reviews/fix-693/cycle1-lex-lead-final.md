# Issue #693 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bugs without an open PR:** none actionable (#22 epic, #305 human-only).
- **Open P2 bugs without PR:** #319, #456 human; phonology/affix `#138` train slices largely have open PRs through **#691** (**#692**).
- **Chosen:** **#693** (P2, `#138` never-silent slice): `phonological_features_execute_action` `_create_with_guid` failure raises instead of sinking to `exec_skips` (parallel to phoneme shell create **#687** / open **#688**).

## Diagnosis

`phonological_features_execute_action` called `_create_with_guid(IFsClosedFeatureFactory, ...)` without catching `RuntimeError`. Exec-skips-only harnesses recorded `LeafExecutionFailure` but no `PHONOLOGICAL_FEATURES` category `Skip`. Sync + Carrier B reporting for this handler remains on open **#583**.

## Resolution

- Wrap shell create in `try`/`except RuntimeError`.
- On failure: optional `DroppedItemRecord` when `_dropped` is wired; `Skip(DEPENDENCY_UNRESOLVED)` when `_exec_skips` is wired; `ActionOutcome.skipped(..., recorded=True)` when either sink is wired.
- Do not run PhonFeatures sync, gloss copy, or Carrier B after a failed create.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue693_phon_features_create_exec_skips.py -q
```

**Verdict: GO** — refs **#693**, **#138**.