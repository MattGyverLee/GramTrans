# Issue #464 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bug lacked an in-flight PR (**#318** / **#307** → open **#343**; **#22** epic; **#305** human-only). Filed and fixed new **P2** **#464** — Preview `_overwrite_reference_decisions` hardcoded `dropped=[]` vs **#138** exec_skips harnesses (batch-141 site #9).

## Diagnosis

`preview._overwrite_reference_decisions` always passed `dropped=[]` into `categories._decide_reference_fields`. `references.append_dropped_once` no-ops when `dropped` is `None`, so host-free harnesses wiring only `context._exec_skips` never saw OVERWRITE-path reference-plan losses in `RunReport.extra_skips`.

## Resolution

- Add `categories._append_dropped_once_or_exec_skip` (drop list when wired, else `Skip` on `context._exec_skips`).
- Extend `_overwrite_reference_decisions` with optional `context`: prefer `context._dropped`, else collect locally and flush to `_exec_skips`.
- Thread `context` through verb-vertical layer-3 planning from `build_run_plan`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue464_overwrite_ref_exec_skips.py tests/unit/test_issue165_preview_followups.py::test_overwrite_reference_decisions_uses_supplied_cache -q
```

**Verdict: GO** — refs **#464**, **#138**, **#165**, **#460**.