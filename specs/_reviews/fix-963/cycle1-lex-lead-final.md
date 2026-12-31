# Issue #963 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bugs without an open PR:** none (#947–#961 have open PRs).
- **Open labeled bugs:** #319 / #456 `ready-for-human` (ineligible).
- **Chosen:** **#963** (P2, `#138` / 038 T030): `matcher._class_name` let unreadable static `ClassName` bypass natural-key subclass eligibility.

## Diagnosis

`getattr(..., "ClassName")` returned `""` on live LCM proxies, so `natural_key_eligibility` never applied `KEY_INELIGIBLE_SUBCLASS_MISMATCH` and `resolve_match` could bind the wrong phonological natural class (or entry type) on an identical scoped name.

## Resolution

- `_class_name` reads via `ICmObject` with offline fake fallback (`matcher.py`).
- Live `.NET` objects with no readable class on subclass-restricted roster classes are ineligible.
- Unit tests in `tests/unit/test_issue963_matcher_class_name.py`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue963_matcher_class_name.py tests/unit/test_038_natural_key.py::test_subclass_restricted_classes_never_match_across_the_subclass -q
```

**Verdict: GO** — refs **#963**, **#138**.