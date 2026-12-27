# Issue #627 — inflection_classes source object exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (**#22**/**#305** human; never-silent **#138** train **#577–#625** on open **#578–#626**).
- **Filed and fixed:** **#627** (P2, **#138** / T033) — `inflection_classes_execute_action` skipped when the source inflection class is absent without appending to `context._exec_skips`, matching **#623**/**#625** and owner-POS reporting on sibling paths.

## Diagnosis

The source scan failure path returned `ActionOutcome.skipped` with default `recorded=False` only. Exec-skips-only harnesses saw no `Skip` on `INFLECTION_CLASSES` for stale planned GUIDs.

## Resolution

- On missing source object, append one `Skip(DEPENDENCY_UNRESOLVED)` on `GrammarCategory.INFLECTION_CLASSES` with detail `source inflection class … not found in the source project`.
- Set `recorded=True` on the skipped outcome when `_exec_skips` is wired.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue627_inflection_classes_source_exec_skips.py -q
```

**Verdict: GO** — closes **#627**; refs **#138**, **#623**, **#625**.