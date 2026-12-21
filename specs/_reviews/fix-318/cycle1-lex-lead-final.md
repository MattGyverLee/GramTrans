# Issue #318 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P1 without an open PR:** this issue (#318) — fix landed on `main` via PR #334 without closing the tracking issue.

## Diagnosis

flexicon `ExampleOperations.ApplySyncableProperties` skipped untyped `TranslationsOC` rows (warning only). GramTrans only reported drops when Apply raised, so untyped example translations vanished with no RunReport line. flexicon >=4.14.0 (#985/#986) keeps untyped rows; older floors still skip them.

## Resolution (on `main`)

- `_report_example_translations_not_copied` reconciles sync payload GUIDs against the created example's `TranslationsOC` after apply.
- `_report_missing_translation_types` strips absent target types from the payload and reports lost `TypeRA`.
- Object-inventory row updated; unit tests in `tests/unit/test_issue318_untyped_example_translations.py`.

Merged via PR #334 (`148c7f3`).

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue318_untyped_example_translations.py -q
```

**NOT live-verified** (host-free unit tests only).

**Verdict: GO** — closes #318.
