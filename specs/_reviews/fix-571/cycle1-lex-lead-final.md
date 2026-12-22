# Issue #571 — adhoc Carrier B exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22/#305 human-scale; **#569** has open PR **#570**).
- **Filed and fixed:** **#571** (P3, **#138** never-silent) — `adhoc_compound_rules_execute_action` swallowed `apply_carrier_b` failures when `context._dropped` was unwired but `context._exec_skips` was wired. Follows **#569** MorphRules sync slice on the same write path.

## Diagnosis

Bare `except Exception: pass` around Carrier B (`strict=False`) hid Description/residue stamp failures from exec_skips-only harnesses while the GUID-created rule shell still reported as transferred.

## Resolution

- On `apply_carrier_b` raise, route through `_report_adhoc_drop` with `field_name="ImportResidue"` and `owner_kind=class_name`, `ctx=context`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue571_adhoc_carrier_b_exec_skips.py \
  tests/unit/test_issue418_adhoc_exec_skips.py -q
```

**Verdict: GO** — closes **#571**; refs **#138**, **#132**.