# Issue #802 — structural UPDATE stratum miss reporting — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none.
- **Open labeled P2 bugs without PR:** **#319** (open PR #775), **#456** (FlexToolsMCP; out of repo scope).
- **Filed and fixed:** **#802** (P2, **#138** never-silent) — `_phon_rule_apply_body` print-only when UPDATE path (`context=None`) cannot resolve `InitialStratumRA` / `FinalStratumRA`.

## Diagnosis

Task-7 structural rebuild calls `_phon_rule_apply_body` with `context=None` and an explicit `dropped` collector. When referenced strata are absent from `target.Strata`, the code printed `[WARN]` to stdout only; coordinator `dropped` / run-report harnesses saw nothing.

## Resolution

- Replace the print-only branch with per-slot `_report_phon_rule_flat_drop` calls (same precedence as **#573**).
- One `DroppedItemRecord` per missing `InitialStratumRA` / `FinalStratumRA` GUID.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue802_phon_rule_update_stratum_miss.py -q
```

**Verdict: GO** — closes **#802**; refs **#138**, **#132**, **#794**.