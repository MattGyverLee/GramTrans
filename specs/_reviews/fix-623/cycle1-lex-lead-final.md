# Issue #623 — stem_names source object exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (**#22**/**#305** human; never-silent **#138** train **#577–#621** on open **#578–#622**).
- **Filed and fixed:** **#623** (P2, **#138** / T033) — `stem_names_execute_action` skipped when the source stem name is absent without appending to `context._exec_skips`, unlike owner-POS reporting (**#599**, open **#600**) and the `extra_skips` shape in **#85**.

## Diagnosis

The source scan failure path returned `ActionOutcome.skipped` with default `recorded=False` only. Exec-skips-only harnesses saw no `Skip` on `STEM_NAMES` for stale planned GUIDs.

## Resolution

- On missing source object, append one `Skip(DEPENDENCY_UNRESOLVED)` on `GrammarCategory.STEM_NAMES` with detail `source stem name … not found in the source project`.
- Set `recorded=True` on the skipped outcome when `_exec_skips` is wired.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue623_stem_names_source_exec_skips.py -q
```

**Verdict: GO** — closes **#623**; refs **#138**, **#599**, **#85**.