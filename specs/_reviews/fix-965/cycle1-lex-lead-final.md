# Issue #965 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bugs without an open PR:** none (#947–#963 have open PRs).
- **Open labeled bugs:** #319 / #456 `ready-for-human` (ineligible).
- **Chosen:** **#965** (P2, `#15` / `#959` sibling): `classify_ref_repoint` stale guard read `tgt_ref.ClassName` via `getattr`.

## Diagnosis

`REPOINT_SKIP_NOT_STALE` compared `getattr(tgt_ref, "ClassName")` to `src_cls`. Live proxies with hidden static `ClassName` never matched, so a valid different referent of the correct type was treated as stale and re-pointed.

## Resolution

- Stale-class comparison uses `_class_name_of(tgt_ref)` (`categories.py`).
- Unit tests in `tests/unit/test_issue965_ref_repoint_stale_classname_read.py`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue965_ref_repoint_stale_classname_read.py tests/unit/test_issue15_ref_repoint.py -q
```

**Verdict: GO** — refs **#965**, **#15**.