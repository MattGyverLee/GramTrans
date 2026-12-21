# Issue #331 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 without an open PR:** none (#22 epic; #318/#307 on open #343; #305 human-only).
- **Chosen:** **#331** (needs-triage bug, no PR) — sense and allomorph `Create` failures in `_walk_lex_entry_closure` / `_walk_entry_allomorphs` swallowed with no `DroppedItemRecord`.

## Diagnosis

Preview plans the entry closure; Move copies senses and allomorphs inline. Two sites used bare `except Exception: continue` (sense loop) or `return` (allomorph `_mk`) with no FR-010 report, so a failed create dropped the sense/allomorph and everything it owns with no explanation. `owned._copy_one_owned_child` already records create failures; these closure-direct creates did not.

## Resolution

- Sense loop: log warning, `_append_dropped_once` with `LexEntry` / `SensesOS` / sense GUID, `reason=f"create failed: {exc}"`, then continue other senses.
- Allomorph `_mk`: same pattern for raised create and `create_with_guid` returning `None`; distinguish `LexemeFormOA` vs `AlternateFormsOS`.

No change when create succeeds.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue331_sense_allomorph_create_drops.py -q
```

**Verdict: GO** — closes #331 acceptance (raise + None paths).