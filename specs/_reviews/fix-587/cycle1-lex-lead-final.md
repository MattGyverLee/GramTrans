# Issue #587 — struct-type Carrier B exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22/#305 human-scale; phonology Carrier B stack **#577–#585** on open **#578–#586**).
- **Filed and fixed:** **#587** (P3, **#138** never-silent) — `feature_struct_types_execute_action` and `phon_feat_types_execute_action` swallowed `apply_carrier_b` when `context._dropped` was unwired.

## Diagnosis

After GUID-preserving create, multistring copy, and FeaturesRS wiring, both struct-type execute paths used bare `except Exception: pass` around Carrier B (same defect class as **#581** on natural classes). Exec-skips-only harnesses treated successful struct-type creates with no `Skip`.

## Resolution

- Add `_report_feat_struc_type_carrier_drop` dual sink (`GrammarCategory.FEATURE_STRUCT_TYPES` / `PHON_FEAT_TYPES`).
- On `apply_carrier_b` raise, report `field_name="ImportResidue"`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue587_feat_type_carrier_exec_skips.py -q
```

**Verdict: GO** — closes **#587**; refs **#138**, **#581**.