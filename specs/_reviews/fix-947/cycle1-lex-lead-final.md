# Issue #947 — idempotency Object read — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bugs without an open PR:** none.
- **Open labeled bugs:** #319 / #456 `ready-for-human` (ineligible).
- **Chosen:** **#947** (P2, `#138` never-silent): `_idempotency_guard` treated every `target.Object` probe exception as absent and returned `(False, None)`, authorizing Create on infrastructure read failures (duplicate-GUID corruption risk).

## Diagnosis

The anti-corruption probe swallows non-absent exceptions into `existing = None`, which is the same return shape as a genuinely missing GUID.

## Resolution

- `_object_guid_probe_exc_means_absent` distinguishes absent-GUID exceptions from read failures.
- Read failures warn on the report sink and return `(True, None)` to skip Create.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue947_idempotency_guard_object_read.py tests/unit/test_038_executor_match_basis.py -q
```

**Verdict: GO** — refs **#947**, **#138**.