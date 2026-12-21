# Issue #537 — ReversalForm ImportError exec_skips — lex-lead cycle 1 (final)

**Verdict: GO**

## Issue selection

No open **P0/P1** bugs lack a dedicated open fix PR (#318/#307 fixed on `main` with open umbrella **#343**; #22 epic). Filed and fixed new **P2** **#537** — **#436** ImportError reporting not landed on the reversal plan/Move stack (**#529–#536**).

## Diagnosis

On `fix-535-reversal-apply-exec-skips`, `_set_reversal_form_alt` already routed WS-miss and .NET write failures through `_report_reversal_drop`, but the host-free `except ImportError: return` path (documented in the function docstring) still dropped non-primary alts silently when harnesses wired only `ctx._exec_skips`.

## Resolution

- Report ImportError via `_report_reversal_drop` with the same `DroppedItemRecord` shape as the existing failure branch (**#372** / **#436**).
- Host-free tests in `tests/unit/test_issue537_reversal_form_import_exec_skips.py`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue537_reversal_form_import_exec_skips.py -q
```

NOT live-verified (host-free unit tests only).

Closes #537. Complements open **#436**/**#437** (parallel base).