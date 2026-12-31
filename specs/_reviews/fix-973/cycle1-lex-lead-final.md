# Issue #973 — compound late ref ClassName read — lex-lead cycle 1 (final)

**Verdict: GO**

## Scope

`_repair_template_and_rule_refs` compound leg now classifies rules with `_class_name_of(src_rule)` instead of `getattr(src_rule, "ClassName", None)`. Live LCM static wrappers that hide `ClassName` no longer skip the #134 late `StratumRA` / owned-MSA `PartOfSpeechRA` pass entirely (#814/#831 siblings; **#971** read-path parity).

## Checks

- Bounded one-line production change on the compound loop only; affix-template leg unchanged.
- Does not alter `_set_ref_if_null` read-back semantics (#831).

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue973_template_rule_refs_classname_read.py \
  tests/unit/test_issue814_late_set_ref_exec_skips.py \
  tests/unit/test_issue831_late_set_ref_readback.py -q
```