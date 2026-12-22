# Issue #575 — ph_environment exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22/#305 human-scale; **#573** has open PR **#574**).
- **Filed and fixed:** **#575** (P2, **#138** never-silent) — `ph_environment_execute_action` logged sync failures but did not route them to `context._exec_skips`, and swallowed `apply_carrier_b` failures when `context._dropped` was unwired. Sibling to **#573** PhonRules flat sync and **#571** adhoc Carrier B.

## Diagnosis

After GUID-preserving create, `Environments.GetSyncableProperties` / `ApplySyncableProperties` failures only hit the logger; exec-skips-only harnesses saw hollow environments with no `Skip`. Carrier B used bare `except Exception: pass` (same defect class as **#571**).

## Resolution

- Add `_report_ph_environment_drop` dual sink (`GrammarCategory.PH_ENVIRONMENT`).
- On sync failure, report `field_name="SyncableProperties"` (retain warning log).
- On `apply_carrier_b` raise, report `field_name="ImportResidue"`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue575_ph_environment_exec_skips.py -q
```

**Verdict: GO** — closes **#575**; refs **#138**, **#16**, **#571**.