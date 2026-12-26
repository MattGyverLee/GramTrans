# Issue #747 — duck-typed ReversalForm exec_skips sink — lex-lead cycle 1 (final)

**Verdict: GO**

## Issue selection

No open **P0/P1** bugs lack an unfixed open PR on `main` (**#735**–**#745** train on open **#736**–**#746**). Filed and fixed new **P2** **#747** — **#138** visibility gap for host-free duck-typed `ReversalForm` alt write failures when harnesses pass throwaway `dropped=[]` and only `context._exec_skips`.

## Diagnosis

`reversals._set_reversal_form_alt` already routed .NET and ImportError failures through `_report_reversal_form_write_failure` (**#436**). The LCM-shaped duck-typed `set_String` path still used inline `if dropped is not None: dropped.append(...)`, so exec-skips-only runs discarded losses into the throwaway list (**#363** covered wired collectors only).

## Resolution

- Route duck-typed `AttributeError`/`TypeError` through `_report_reversal_form_write_failure` (canonical `context._dropped` → `context._exec_skips` → local `dropped` precedence).
- Add `tests/unit/test_issue747_reversal_duck_exec_skips.py` for `dropped=[]` + `ctx._exec_skips` posture.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue747_reversal_duck_exec_skips.py tests/unit/test_issue363_reversal_form_alt_drop.py tests/unit/test_issue436_reversal_form_exec_skips.py -q
```

NOT live-verified (host-free unit tests only).

Closes #747. Follow-up to **#363** / **#436**.