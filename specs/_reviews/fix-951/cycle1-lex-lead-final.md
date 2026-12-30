# Issue #951 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bugs without an open PR:** none (#947/#949 have open PRs).
- **Open labeled bugs:** #319 / #456 `ready-for-human` (ineligible).
- **Chosen:** **#951** (P2, `#178` / `#138`): `_class_matches` let unreadable live `ClassName` bypass `expected_class`.

## Diagnosis

Non-`str` `ClassName` returned True for every expected class (intended for duck fakes only). Live objects with `ClassName` None or raising therefore passed the wrong-type guard.

## Resolution

- Catch `ClassName` read exceptions → non-match + warning.
- Non-`str` `ClassName` on `.NET` objects → non-match + warning; offline fakes unchanged.
- Unit tests in `tests/unit/test_issue951_class_matches_classname_read.py`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue951_class_matches_classname_read.py -q
```

**Verdict: GO** — refs **#951**, **#178**, **#138**.