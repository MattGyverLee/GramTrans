# Issue #859 — reversals SensesRS Add read-back — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bug without an open PR (#22, #305 human-scale; #319/#456 `ready-for-human`; #837–#857 have open PRs). Self-filed **#859** — `_link_remaining_senses` treated non-raising `SensesRS.Add` as success (#361 only covered raising failures).

## Diagnosis

Move could finish with reversal entries missing sense links and zero run-report line when LCM/pythonnet accepted `Add` without changing membership — the same silent no-op class closed on `owned._link_resolved_item` (#851) and `_add_resolved_to_reference_collection` (#839).

## Resolution

- Reuse `categories._collection_already_has` for pre- and post-Add GUID read-back.
- On absence, `_report_reversal_drop` with `WRITE_FAILED` detail (#525/exec_skips parity).
- When Add raised but read-back confirms presence, log warning only (#111 parity).

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue859_reversal_senses_readback.py \
  tests/unit/test_issue361_reversal_senses_link.py \
  tests/unit/test_issue525_reversal_senses_exec_skips.py -q
```

**Verdict: GO** — Fixes #859; refs #132 / #138.