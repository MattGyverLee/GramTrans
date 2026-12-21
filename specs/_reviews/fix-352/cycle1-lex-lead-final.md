# Issue #352 — sub-sense pictures import — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 without a dedicated open PR:** none (#318/#307 await merge in #343; #305/#22 human-only).
- **Chosen:** new **P2** **#352** (never-silent gap on sub-sense `PicturesOS`; no in-flight PR).

## Diagnosis

Recursive `SensesOS` copies finish glossary/domain/appendix/thesaurus wiring in `_apply_full_sense_reference_fields` / `_plan_full_sense_reference_decisions`, then lazily import `pictures` for the #136 parity seam. On `ImportError` both paths returned with **no** `DroppedItemRecord`, so sub-sense pictures could vanish with no run-report line while other reference fields succeeded. Sibling pattern: **#350** (categories import on the same pass).

## Resolution

- `_lazy_import_pictures()` centralizes the deferred import.
- `_report_subsense_pictures_import_failed()` appends one drop per skipped pass (Move and Preview).
- Unit tests monkeypatch the lazy import to fail.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue352_subsense_pictures_import.py -q
```

**NOT live-verified** (host-free; `ImportError` path is harness-only in practice).

**Verdict: GO** — closes #352.