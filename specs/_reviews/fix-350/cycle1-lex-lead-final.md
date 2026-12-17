# Issue #350 — sub-sense categories import — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 without a dedicated open PR:** none on unfixed `main` (#318/#307 fixes await merge in #343; #305/#22 human-only).
- **Chosen:** new **P2** **#350** (never-silent gap; no in-flight PR).

## Diagnosis

Recursive `SensesOS` copies call `_apply_full_sense_reference_fields` (Move) and `_plan_full_sense_reference_decisions` (Preview) to reuse the same sense reference pass as top-level senses. Both lazily import `categories`. On `ImportError` they logged and returned with **no** `DroppedItemRecord`, so glossary/domain/appendix/thesaurus wiring on a sub-sense could vanish with no run-report line (Principle I). Sibling pattern: **#344** (collection `Add` after `apply_reference`).

## Resolution

- `_lazy_import_categories()` centralizes the deferred import.
- `_report_subsense_categories_import_failed()` appends one drop per skipped pass (Move and Preview).
- Unit tests monkeypatch the lazy import to fail.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue350_subsense_categories_import.py -q
```

**NOT live-verified** (host-free; `ImportError` path is harness-only in practice).

**Verdict: GO** — closes #350.