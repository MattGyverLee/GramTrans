# Issue #325 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 without an open PR:** #318 and #307 are fixed on `main` (merged #334 / #307) but issues still open; #22/#305 are epic-scale or human-only.
- **Chosen:** **#325** (bug, needs-triage) — `_apply_child_refs` swallowed `AttributeError`/`TypeError` from `apply_reference` with `continue` and no `DroppedItemRecord`. Bundled in open PR #337 but not merged; this PR lands the slice alone.

## Diagnosis

Owned-child reference wiring routes each `child_refs` row through `references.apply_reference`. `RuntimeError` and `UnmappedItemClassError` already became drop records; `(AttributeError, TypeError)` did not, so a binding failure on a live LCM host (or a host-free fake that raises `TypeError`) lost the reference with no RunReport line — the same never-silent gap closed for `_reproduce_msenv_features_oa` (#307) and resolved-link `Add` legs (#316).

## Resolution

- On `(AttributeError, TypeError)` from `apply_reference`, append a `DroppedItemRecord` with reason `apply_reference failed: {ExcType}: {msg}` (same shape as the existing `RuntimeError` path).
- Unit test drives `_apply_child_refs` with a stub `apply_reference` that raises `TypeError`.

No change when `apply_reference` succeeds.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue325_apply_child_refs.py \
  tests/unit/test_issue132_ref_collection_add.py -q
```

**Verdict: GO** — closes #325.