# Issue #961 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bugs without an open PR:** none (#947–#959 have open PRs).
- **Open labeled bugs:** #319 / #456 `ready-for-human` (ineligible).
- **Chosen:** **#961** (P2, `#138`): `_resolved_class_name` let empty `ClassName` bypass 038 class guard.

## Diagnosis

`getattr` on the uncast proxy returned `""`, so `resolve_planned_destination` and the T036 idempotency reuse branch skipped wrong-class checks on live LCM.

## Resolution

- Read class via `ICmObject` in `_resolved_class_name`; `_planned_destination_class_mismatch` refuses live objects that stay unreadable.
- Idempotency reuse no longer treats empty class on live targets as a match.
- Unit tests in `tests/unit/test_issue961_resolved_class_name.py`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue961_resolved_class_name.py tests/unit/test_038_executor_match_basis.py -q
```

**Verdict: GO** — refs **#961**, **#138**.