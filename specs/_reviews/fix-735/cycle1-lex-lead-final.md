# Issue #735 — lex-lead cycle 1 (final)

## Issue selection

No open P0/P1 bug without an open PR (#22/#305 human-only; #733 on open **#734**). Selected new slice **#735** (P2, part of **#138**): `_report_scalar_drop` / `_report_custom_field_drop` still preferred closure-local `dropped` (including throwaway `[]`) over `context._exec_skips`, regressing the intent of closed **#414** / **#416**.

## Diagnosis

`_walk_lex_entry_closure` builds `dropped=[]` when only `context._exec_skips` is wired. Supplemental + custom reporters treated any non-`None` `dropped` as authoritative, so host-free harnesses never saw entry-closure scalar/custom losses.

## Resolution

- Precedence on both reporters: `context._dropped` → `context._exec_skips` → local `dropped`.
- Unit tests for `dropped=[]` + exec_skips-only wiring; existing #414/#416 `dropped=None` tests unchanged.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue735_scalar_custom_throwaway_exec_skips.py \
  tests/unit/test_issue414_scalar_exec_skips.py \
  tests/unit/test_issue416_custom_exec_skips.py -q
```

## QC

- Sink routing only; no new fields transferred or classification changes.

## Domain

- Matches **#138** never-silent contract and **#733** / `_report_entry_closure_create_failure` precedence.

**Verdict: GO**