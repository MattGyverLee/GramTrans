# Issue #633 — affixes source object exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (**#22**/**#305** human; never-silent **#138** train **#577–#631** on open **#578–#632**).
- **Filed and fixed:** **#633** (P2, **#138** / T033) — `affixes_execute_action` skipped when the source affix LexEntry is absent without appending to `context._exec_skips`, matching **#629**/**#631** and sibling morphology leaf handlers.

## Diagnosis

The source scan failure path returned `ActionOutcome.skipped` with default `recorded=False` only. Exec-skips-only harnesses saw no `Skip` on `AFFIXES` for stale planned GUIDs.

## Resolution

- On missing source entry, append one `Skip(DEPENDENCY_UNRESOLVED)` on `GrammarCategory.AFFIXES` with detail `source affix LexEntry … not found in the source project`.
- Set `recorded=True` on the skipped outcome when `_exec_skips` is wired.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue633_affixes_source_exec_skips.py -q
```

**Verdict: GO** — closes **#633**; refs **#138**, **#629**, **#631**.