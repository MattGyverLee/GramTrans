# Issue #605 — semantic_domains Carrier B exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22/#305 human-scale; phonology/affix + entry-type Carrier B train **#577–#603** on open **#578–#604**).
- **Filed and fixed:** **#605** (P3, **#138** never-silent) — `semantic_domains_execute_action` had no dual sink around `apply_carrier_b`.

## Diagnosis

After GUID-preserving create, owner placement, and multistring copy, Carrier B failures were not reported on `context._exec_skips` when `context._dropped` was unwired (same defect class as **#603** on complex form types and **#601** on variant types).

## Resolution

- Wire both demoted-parent and normal exit paths through `_stamp_entry_type_carrier_b` with `GrammarCategory.SEMANTIC_DOMAINS` and owner kind `ICmSemanticDomainFactory`.
- On `apply_carrier_b` raise, report `field_name="ImportResidue"`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue605_semantic_domain_carrier_exec_skips.py -q
```

**Verdict: GO** — closes **#605**; refs **#138**, **#603**.