# Issue #631 — affix_templates source object exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (**#22**/**#305** human; never-silent **#138** train **#577–#629** on open **#578–#630**).
- **Filed and fixed:** **#631** (P2, **#138** / T033) — `affix_templates_execute_action` skipped when the source affix template is absent without appending to `context._exec_skips`, matching **#623**/**#625**/**#627**/**#629** and owner-POS reporting on sibling paths.

## Diagnosis

The source-scan `else` branch set `ActionOutcome.skipped` with default `recorded=False` only. Exec-skips-only harnesses saw no `Skip` on `AFFIX_TEMPLATES` for stale planned GUIDs (detail shape already anticipated in **#85**).

## Resolution

- On missing source object, append one `Skip(DEPENDENCY_UNRESOLVED)` on `GrammarCategory.AFFIX_TEMPLATES` with detail `source affix template … not found in the source project`.
- Set `recorded=True` on the skipped outcome when `_exec_skips` is wired.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue631_affix_templates_source_exec_skips.py -q
```

**Verdict: GO** — closes **#631**; refs **#138**, **#623**, **#625**, **#627**, **#629**, **#85**.