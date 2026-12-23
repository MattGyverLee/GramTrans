# Issue #629 — slots source object exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (**#22**/**#305** human; never-silent **#138** train **#577–#627** on open **#578–#628**).
- **Filed and fixed:** **#629** (P2, **#138** / T033) — `slots_execute_action` skipped when the source affix slot is absent without appending to `context._exec_skips`, matching **#623**/**#625**/**#627** and owner-POS reporting on sibling paths.

## Diagnosis

The source scan failure path returned `ActionOutcome.skipped` with default `recorded=False` only. Exec-skips-only harnesses saw no `Skip` on `SLOTS` for stale planned GUIDs.

## Resolution

- On missing source object, append one `Skip(DEPENDENCY_UNRESOLVED)` on `GrammarCategory.SLOTS` with detail `source affix slot … not found in the source project`.
- Set `recorded=True` on the skipped outcome when `_exec_skips` is wired.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue629_slots_source_exec_skips.py -q
```

**Verdict: GO** — closes **#629**; refs **#138**, **#623**, **#625**, **#627**.