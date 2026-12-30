# Issue #936 — target.Object GUID read — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bugs without an open PR:** none.
- **Open labeled bugs:** #319 / #456 `ready-for-human` (ineligible for cron slice).
- **Chosen:** **#936** (P2, `#138` never-silent): `_target_object_by_guid` swallowed `target.Object(guid)` read failures and `plan_morph_bundles` mislabeled them as **referent not copied to target** (#924 fixed source getters; this is the target lookup symmetric gap).

## Diagnosis

`except Exception: return None` on `target.Object` made COM/host failures look like a missing copied referent. `_resolve_ref` always emitted the FR-016 **not copied** drop for unresolved refs.

## Resolution

- Report read failures on `target.Object` via `_report_drop` / exec_skips.
- Return `IdentityRef.target_lookup_read_failed=True` so **not copied** is not emitted for the same failure.
- Add `IdentityRef.target_lookup_read_failed` field (default False).

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue936_target_guid_read_exec_skips.py -q
```

**Verdict: GO** — refs **#936**, **#138**.