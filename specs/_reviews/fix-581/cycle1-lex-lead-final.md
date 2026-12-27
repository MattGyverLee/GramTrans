# Issue #581 — natural_classes Carrier B exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22/#305 human-scale).
- **P2 bugs with open PR:** **#577** → **#578**, **#579** → **#580**.
- **Filed and fixed:** **#581** (P3, **#138** never-silent) — `natural_classes_execute_action` swallowed `apply_carrier_b` when `context._dropped` was unwired.

## Diagnosis

After GUID-preserving create and property/segment wiring, Carrier B used bare `except Exception: pass` (same defect class as **#575** / **#571** on sibling phonology paths). Exec-skips-only harnesses saw successful natural-class creates with no `Skip`.

## Resolution

- Add `_report_natural_class_drop` dual sink (`GrammarCategory.NATURAL_CLASSES`, owner kind = subtype `class_name`).
- On `apply_carrier_b` raise, report `field_name="ImportResidue"`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue581_nc_carrier_exec_skips.py -q
```

**Verdict: GO** — closes **#581**; refs **#138**, **#575**.