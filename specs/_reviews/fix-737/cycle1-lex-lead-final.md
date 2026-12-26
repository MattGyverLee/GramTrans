# Issue #737 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bugs lacked an in-flight PR (**#22** epic; **#305** human-only; **#735** on open **#736**). Newly filed **P2** **#737** — Move `_walk_entry_allomorphs` NEEDS_MANUAL subclass gate used raw `_append_dropped_once` on closure throwaway `dropped=[]`, hiding losses from harnesses wiring only `context._exec_skips` (Preview twin already used `_append_dropped_once_or_exec_skip`).

## Diagnosis

`_dispatch_allomorph_subclass` returns `None` for unsupported `IMoForm` classes. Preview reports via ctx-aware helper; Move appended only to the per-walk `dropped` list. Create/sync failures on the same walk already call `_report_entry_closure_create_failure` (#434); this gate was the remaining asymmetry.

## Resolution

- Route NEEDS_MANUAL Move reporting through `_report_entry_closure_create_failure(dropped, record, context)`.
- Host-free test: `tests/unit/test_issue737_needs_manual_allomorph_exec_skips.py`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue737_needs_manual_allomorph_exec_skips.py \
  tests/unit/test_issue434_closure_create_exec_skips.py -q
```

**NOT live-verified** (host-free unit tests only).

**Verdict: GO** — closes #737; refs #138.