# Issue #757 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22/#305 human-scale; **#755**/**#751** on open **#756**/**#752**).
- **Open labeled P2 without PR:** **#319** / **#456** `ready-for-human`; infra / human verification only.
- **Filed and fixed:** **#757** (P2, **#138** never-silent) — `_record_update_scalar_failure` / `_record_enrichment_pass_failure` checked `if dropped is not None` before `context._exec_skips`, so throwaway `dropped=[]` hid UPDATE failures after closed **#388** (`dropped=None` only).

## Diagnosis

Harness Move paths that materialize `dropped=[]` on `_execute_update_semantic` while validating via `context._exec_skips` discarded scalar/enrichment exception records. Production `execute()` still passes the real `_dropped` list or folds returned `Skip` instances into `extra_skips`.

## Resolution

- `_route_update_semantic_failure` with sink precedence: `context._dropped` → `context._exec_skips` → local `dropped` → returned `Skip`.
- Optional `context` on `_execute_update_semantic` and both record helpers.
- `tests/unit/test_issue757_update_throwaway_exec_skips.py`

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue757_update_throwaway_exec_skips.py tests/unit/test_issue388_update_drop_sink.py tests/unit/test_issue132_update_scalar_failure.py tests/unit/test_issue132_update_enrichment_failure.py -q
```

**Verdict: GO** — closes **#757**; refs **#138**, **#388**, **#132**.