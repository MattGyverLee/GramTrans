# Issue #344 — `_apply_child_refs` categories ImportError — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bugs lack an open PR with unfixed code on `main` (#318/#307 fixes merged; #331 on open PR #370; #22/#305 human-scale). Selected **#344** (never-silent owned-child path): a resolved non-atomic reference could vanish when the lazy `categories` import failed, with only a log line.

## Diagnosis

In `owned._apply_child_refs`, collection-valued `child_refs` call `apply_reference` first, then `_categories._add_resolved_to_reference_collection`. The `ImportError` handler logged a warning and returned without appending a `DroppedItemRecord`, unlike `categories._call_apply_reference` on the entry/sense path (Principle I).

## Resolution

- On `ImportError`, append a `DroppedItemRecord` naming owner, field, source item, and reason `reference collection write failed: categories import failed: …`.
- Keep the existing warning log (now with exception info).

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue344_child_refs_import.py -q
```

**Verdict: GO** — closes #344.