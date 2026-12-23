# Issue #635 — stems source object exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (**#22**/**#305** human; never-silent **#138** train **#577–#633** on open **#578–#634**).
- **Filed and fixed:** **#635** (P2, **#138** / T033) — `stems_execute_action` skipped when the source stem LexEntry is absent without appending to `context._exec_skips`, matching **#633** and sibling morphology leaf handlers.

## Diagnosis

The source scan failure path returned `ActionOutcome.skipped` with default `recorded=False` only. Exec-skips-only harnesses saw no `Skip` on `STEMS` for stale planned GUIDs.

## Resolution

- On missing source entry, append one `Skip(DEPENDENCY_UNRESOLVED)` on `GrammarCategory.STEMS` with detail `source stem LexEntry … not found in the source project`.
- Set `recorded=True` on the skipped outcome when `_exec_skips` is wired.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue635_stems_source_exec_skips.py -q
```

**Verdict: GO** — closes **#635**; refs **#138**, **#633**.