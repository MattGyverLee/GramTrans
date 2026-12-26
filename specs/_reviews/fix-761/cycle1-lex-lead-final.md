# Issue #761 — OVERWRITE throwaway dropped exec_skips — lex-lead cycle 1 (final)

**Verdict: GO**

## Issue selection

No open **P0/P1** bug without an open PR (**#22**/**#305** human-scale; **#138** train **#725**–**#759** on open PRs). Filed and fixed **#761** (**P2**, **#138**) — Move `_execute_overwrite` hid FR-010 losses when harnesses passed throwaway `dropped=[]` and only `context._exec_skips`.

## Diagnosis

Unlike Preview #460, `_execute_overwrite` always materialized a local `dropped=[]`. SenseTypeRA fallback and `_apply_reference_fields` failure arms appended only to that list. Canonical `_append_dropped_once_or_exec_skip` treated any non-`None` list (including `[]`) as authoritative, so exec-skips-only harnesses never saw OVERWRITE losses.

## Resolution

- `_overwrite_drop_collector` + optional `context` on `_execute_overwrite`.
- SenseTypeRA fallback via `_append_dropped_once_or_exec_skip` with `context`.
- Thread `context` through `_apply_reference_fields` / `_call_apply_reference` Clear and exception arms.
- Final `_append_dropped_once_or_exec_skip`: `context._dropped` → `context._exec_skips` → local `dropped` (#761).
- Mirror #749 precedence on `references.append_dropped_once` for OVERWRITE `decide_reference` drops.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue761_overwrite_exec_skips.py tests/unit/test_overwrite_blanking.py::test_overwrite_sense_unresolved_custom_sense_type_yields_dropped_record -q
```

NOT live-verified (host-free unit tests only).

Closes **#761**. Part of **#138**; follows **#464** / open **#749**.