# Issue #589 — affix template Carrier B exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22/#305 human-scale; phonology Carrier B stack **#577–#587** on open **#578–#588**).
- **Filed and fixed:** **#589** (P3, **#138** never-silent) — `affix_templates_execute_action` swallowed `apply_carrier_b` when `context._dropped` was unwired.

## Diagnosis

After GUID-preserving create, MorphRules sync, slot wiring, and StratumRA, Carrier B used bare `except Exception: pass` (same defect class as **#581** / **#571** on sibling grammar execute paths). Exec-skips-only harnesses saw successful affix-template creates with no `Skip`.

## Resolution

- Add `_report_affix_template_carrier_drop` dual sink (`GrammarCategory.AFFIX_TEMPLATES`, owner kind `MoInflAffixTemplate`).
- On `apply_carrier_b` raise, report `field_name="ImportResidue"`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue589_affix_template_carrier_exec_skips.py -q
```

**Verdict: GO** — closes **#589**; refs **#138**, **#571**.