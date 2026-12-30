# Issue #949 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bugs without an open PR:** none (#947 has open PR #948).
- **Open labeled bugs:** #319 / #456 `ready-for-human` (ineligible).
- **Chosen:** **#949** (P2, `#138` never-silent): `_idempotency_guard` mislabeled unreadable `ClassName` as wrong-class skip (#947 symmetric on the reuse branch).

## Diagnosis

`except Exception: classname = None` on `existing.ClassName` made host read failures look like a class mismatch. The guard skipped Create and failed to reuse a present same-class object.

## Resolution

- `_idempotency_reuse_existing_object`: on `ClassName` read failure, verify via expected LCM interface cast; reuse on success, skip create on cast/read failure, keep mismatch path when cast proves wrong type.
- Unit tests in `tests/unit/test_issue949_idempotency_guard_classname_read.py`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue949_idempotency_guard_classname_read.py -q
```

**Verdict: GO** — refs **#949**, **#138**.