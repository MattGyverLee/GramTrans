# Issue #825 — adhoc late RestOf Insert read-back — lex-lead cycle 1 (final)

**Verdict: GO**

## Scope

`_repair_adhoc_prohib_chain` now read-backs `RestOfAllosRS` / `RestOfMorphsRS` `Insert` before incrementing `writes`. Failed read-back or raising `Insert` reports via existing `_drop` → `_report_adhoc_drop` (dropped list or `context._exec_skips`), matching #132 allomorph `PhoneEnvRC` and `_insert_missing_in_order`.

## Checks

- Bounded change: one loop in `_repair_adhoc_prohib_chain`, optional `reason` on nested `_drop`, two unit tests; absent-member and idempotent #134 tests unchanged.
- Umbrella #138 / #134 late repair; does not overlap open phon-rule RHS slices (#816–#823).
- Regression surface: `WRITE_FAILED` + read-back wording, `ADHOC_COMPOUND_RULES` / `DEPENDENCY_UNRESOLVED` on exec-skips-only harness.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue825_adhoc_late_rest_insert_readback.py \
  tests/unit/test_issue134_late_rule_refs.py \
  tests/unit/test_issue808_adhoc_late_repair_exec_skips.py -q
```