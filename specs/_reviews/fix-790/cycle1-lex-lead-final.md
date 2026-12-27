# Issue #790 — ph_environment drop sink — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

Bounded **#138** throwaway-`dropped=[]` slice on `_report_ph_environment_drop`; sibling to **#575** (execute path already passes `context._dropped`, not a throwaway list).

## Diagnosis

Helper gated on `if dropped is not None` before `context._exec_skips`, so `dropped=[]` + exec-skips-only harnesses discarded PhEnvironment field losses.

## Resolution

Canonical precedence: `context._dropped` → `context._exec_skips` → local `dropped`.

## Verification

```
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue790_ph_environment_throwaway_exec_skips.py \
  tests/unit/test_issue575_ph_environment_exec_skips.py -q
```

## Verdict

**GO** — minimal sink reorder; no execute-path behavior change when `dropped is None`.