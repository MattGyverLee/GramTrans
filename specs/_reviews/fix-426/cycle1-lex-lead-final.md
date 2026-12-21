# Issue #426 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bugs lack an open PR with unfixed code on `main` (#318/#307 on open #343; #22 epic; #305 human-only). **#424** already has open **#425**; **#422** has **#423**. Selected newly filed **#426** — `EntryRefsOS` out-of-closure drops from `_report_dropped_entry_refs` that still only reached a wired `dropped` list.

## Diagnosis

`_report_dropped_entry_refs` appended `DroppedItemRecord`s only when callers passed a `dropped` collector. Harnesses that wire `context._exec_skips` but omit `dropped` lost variant/complex-form ref losses from `RunReport.extra_skips` (#138 visibility gap). Full `transfer.execute` wires both; partial contexts and host-free tests are affected.

## Resolution

- Add `_report_entry_ref_drop` (dual sink: `dropped` when wired, else `Skip` on `ctx._exec_skips`, category `STEMS`, matching **#424**/**#402**).
- Route `_report_dropped_entry_refs` through it; thread existing `context` (Move and Preview already share this function).
- Host-free tests: `tests/unit/test_issue426_entryref_exec_skips.py`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue426_entryref_exec_skips.py -q
```

**NOT live-verified** (host-free unit tests only).

**Verdict: GO** — closes #426, refs #138.