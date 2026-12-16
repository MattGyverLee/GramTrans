# Issue #325 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 without an open PR:** none actionable (#318/#307 fixed on `main`; #22/#305 epic or human-only).
- **Chosen (P2/P3 fallback):** **#325** — `_apply_child_refs` swallowed `AttributeError`/`TypeError` from `apply_reference`; live .NET failures outside those types were also unreported.

## Diagnosis

Owned-child reference wiring routes each `child_refs` row through `references.apply_reference`. `UnmappedItemClassError` was recorded; `RuntimeError` was recorded; `(AttributeError, TypeError)` used bare `continue` with no `DroppedItemRecord`. Any other exception (typical pythonnet/LCM surface on a live host) escaped the two-tier handler entirely — the same never-silent gap `#316` closed on `_call_apply_reference`.

## Resolution

- Replace the `RuntimeError` / `(AttributeError, TypeError)` split with one `except Exception` arm that logs (error for `RuntimeError`, warning otherwise) and appends the same `DroppedItemRecord` shape categories uses (`apply_reference failed: {ExcType}: {msg}`).
- Unit tests cover `TypeError` and a stand-in CLR-style exception.

No change when `apply_reference` succeeds.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue325_apply_child_refs.py \
  tests/unit/test_issue132_ref_collection_add.py -q
```

**Verdict: GO** — closes #325.