# Issue #821 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

No open **P0/P1** without an open PR (#22, #305 human-only). **#816** / **#819** have open PRs (unresolved-member exec_skips + Req/Excl wiring). Filed and fixing **#821** — `#134` late `InputPOSesRC` repair counts `Add` without read-back (silent no-op parity gap vs allomorph `PhoneEnvRC` in #132).

## Diagnosis

`_repair_rule_input_poses` calls `InputPOSesRC.Add` and bumps `writes` without confirming the member landed. LCM/pythonnet can no-op `Add` without raising; the allomorph late pass already read-backs via `_infl_feat_in_collection` (#132).

## Resolution

- Wrap late `InputPOSesRC.Add` with read-back; count writes only on confirmed membership.
- On failure, `_report_dropped_rule_ref(..., context=context)` with create-time-aligned reason text.

## Verification

- New unit test with `_NoOpAddSeq` on `InputPOSesRC`.
- `tests/unit/test_issue134_med_ref_repair.py`

**Verdict: GO**