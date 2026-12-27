# Issue #583 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

No open P0/P1 bug without an open PR (**#305**, **#22** human-scoped). Filed slice **#583** on `phonological_features_execute_action` exec_skips sink — same defect class as merged **#575** and open **#577**/**#579**/**#581** train. Umbrella **#138**.

## Diagnosis

After GUID-preserving create, `phonological_features_execute_action` swallowed PhonFeatures sync (`AttributeError`/`TypeError` only) and Carrier B (`except Exception: pass`) with no dual sink when `context._dropped` is absent.

## Fix review

- `_report_phonological_feature_drop` mirrors `_report_ph_environment_drop` / pending `_report_strata_drop`.
- Sync path broadened to `Exception` with warning log + `SyncableProperties` report (aligned with phoneme/environment fixes).
- Host-free tests cover sync + Carrier B for both `_exec_skips` and `_dropped`.

## Verdict

**GO** — bounded reporting fix; no LCM write semantic change; tests green.