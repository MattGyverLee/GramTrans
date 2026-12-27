# Issue #741 — phon-rule throwaway drop sink — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bug without a dedicated open PR (#22/#305 human-only; **#735**–**#739** on open **#736**–**#740**). Filed and fixed new **P2** **#741** — **#138** phon-rule apply reporters lost losses to throwaway `dropped=[]` when only `context._exec_skips` was wired (sibling to closed **#573** / **#394** with `dropped is None` only).

## Diagnosis

`_report_phon_rule_flat_drop` and the T120 RHS / StrucDesc / NC-constraint / rule-ref reporters gated on `if dropped is not None` before consulting `context._exec_skips`. Harness paths that pass throwaway `dropped=[]` (same shape as **#739** on entry-closure MSA) therefore hid phon-rule losses from `RunReport.extra_skips`.

## Resolution

- Add `_report_phon_rule_drop_sink` with precedence `context._dropped` → `context._exec_skips` → local `dropped`.
- Route all five phon-rule reporters through it without changing drop identity or skip detail strings.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue741_phon_rule_throwaway_exec_skips.py \
  tests/unit/test_issue573_phonrules_sync_exec_skips.py \
  tests/unit/test_038_t120_rhs_partial_loss.py -q
```

**Verdict: GO** — closes #741 (host-free unit tests only; not live-verified).