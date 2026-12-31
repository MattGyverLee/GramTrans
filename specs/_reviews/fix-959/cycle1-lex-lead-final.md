# Issue #959 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bugs without an open PR:** none (#947–#957 have open PRs).
- **Open labeled bugs:** #319 / #456 `ready-for-human` (ineligible).
- **Chosen:** **#959** (P2, `#15` / `#957` sibling): `classify_ref_repoint` rejected GUID-matched targets when live `ClassName` was unreadable.

## Diagnosis

`getattr(referent, "ClassName", None) != src_cls` treated unreadable live `ClassName` as a class mismatch, so LINK stale-ref re-point reported `REPOINT_SKIP_UNRESOLVED` despite a GUID hit in `tgt_by_guid`.

## Resolution

- Added `_ref_repoint_referent_class_ok` (interface-cast fallback, same family as #957).
- `src_cls` from `_class_name_of`.
- Unit tests in `tests/unit/test_issue959_ref_repoint_classname_read.py`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue959_ref_repoint_classname_read.py tests/unit/test_issue15_ref_repoint.py -q
```

**Verdict: GO** — refs **#959**, **#15**.