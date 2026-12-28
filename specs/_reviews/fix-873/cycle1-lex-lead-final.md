# Issue #873 — ReversalForm alt read-back — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none.
- **Open labeled bugs:** #319 / #456 ready-for-human; #837–#871 slices have open PRs.
- **Filed and fixed this run:** **#873** (P2, **#138**/**#132**) — `_set_reversal_form_alt` treated non-raising multistring writes as success without read-back.

## Diagnosis

Duck-typed and live `.NET` `ReversalForm` writes returned after `set_string` / `set_String` when no exception was raised. Silent LCM/pythonnet no-ops left the alt empty while Move continued — unlike raised-write reporting from **#363** / **#436**.

## Resolution

- Add `_read_reversal_form_alt_text` and `_confirm_reversal_form_alt_written` in `reversals.py`.
- After each write attempt, compare read-back text to the requested alt; failures route through `_report_reversal_form_write_failure` with `WRITE_FAILED` + read-back detail (**#831** parity).

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue873_reversal_form_alt_readback.py \
  tests/unit/test_issue363_reversal_form_alt_drop.py \
  tests/unit/test_issue747_reversal_duck_exec_skips.py \
  tests/unit/test_reversal_walk.py -q
```

**Verdict: GO** — closes **#873**; refs **#138**, **#132**.