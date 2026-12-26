# Issue #745 — lex-lead cycle 1 (final)

## Diagnosis

Open P0/P1 without an open PR: none (#22 epic, #305 human-only). Selected **#745** (P2, `#138` never-silent slice): `wordforms._report_bundle_ref_set_failure` still preferred closure-local `dropped` when non-`None`, so throwaway `dropped=[]` hid morph-bundle `BUNDLE_REF_SET_FAILED_REASON` losses from `RunReport.extra_skips` even when only `context._exec_skips` was wired. Closed **#484** fixed the `dropped is None` path only.

## Resolution

- Canonical sink precedence on `_report_bundle_ref_set_failure`: `context._dropped` → `context._exec_skips` → local `dropped` (same contract as `_report_entry_closure_create_failure` / **#743**).
- Unit test for throwaway `dropped=[]` + exec_skips-only wiring.

## Verification

- `tests/unit/test_issue745_bundle_ref_throwaway_exec_skips.py`
- `tests/unit/test_issue484_morph_bundle_wire_exec_skips.py` (unchanged)

**Verdict: GO** — refs **#745**, **#138**.