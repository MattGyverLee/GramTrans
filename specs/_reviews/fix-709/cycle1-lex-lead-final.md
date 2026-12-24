# Issue #709 — entry closure create exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22/#305 human-scale; **#138** train through **#707** on open **#708**).
- **Filed and fixed:** **#709** (P2, **#138** never-silent) — `_walk_lex_entry_closure` re-raised `ILexEntryFactory.Create` failures; **#633** / **#635** (open chain) cover missing source only; **#434** covers sense/allomorph create inside the same closure.

## Diagnosis

Affix/stem writes call `ILexEntryFactory.Create(Guid, lex_db)` unguarded. On failure the exception escaped `transfer.execute`, so exec-skips-only harnesses saw `LeafExecutionFailure` without an `AFFIXES`/`STEMS` skip. Returning `None` from the closure without updating `affixes_execute_action` would also have let `None` count as an add.

## Resolution

- `_report_dropped_entry_create_failure` reuses `_report_entry_closure_create_failure` for `_dropped` / `_exec_skips`.
- Failed entry create returns `None` when a sink is wired; fail-loud re-raise otherwise (#48).
- `affixes_execute_action` mirrors stems for `None` closure with `recorded=_exec_skip_recorded_for(...)`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue709_entry_create_exec_skips.py -q
```

**Verdict: GO** — closes **#709**; refs **#138**, **#633**, **#635**, **#434**.