# Issue #430 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bugs lack an open PR with unfixed code on `main` (#318/#307 on open **#343**; **#22** epic; **#305** human-only). **#428** has open **#429**; **#426** has **#427**. Selected newly filed **#430** — C1 `_run_entryref_create_pass` degraded-create drops used a throwaway local `dropped=[]` when `context._dropped` was unset.

## Diagnosis

Factory-degraded LexEntryRef creates call `_append_dropped_once` on a list substituted for a missing collector. That list is discarded at return, so harnesses wiring only `context._exec_skips` never see the loss on `RunReport.extra_skips` (#138 visibility gap). Returned `Skip` objects cover unresolved entries only, not degraded creates.

## Resolution

- Add `_report_entry_ref_drop` dual sink (`dropped` when wired, else `Skip` on `ctx._exec_skips`, `STEMS` / `DEPENDENCY_UNRESOLVED`).
- Route C1 degraded-create reporting and `_report_dropped_entry_refs` through it (same helper shape as **#426** on **#427**).
- Host-free tests: `tests/unit/test_issue430_entryref_create_exec_skips.py`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue430_entryref_create_exec_skips.py tests/unit/test_027_entryref_reproduction.py::test_entryref_create_pass_degrades_when_factory_unavailable -q
```

**NOT live-verified** (host-free unit tests only).

**Verdict: GO** — closes #430; refs #138.