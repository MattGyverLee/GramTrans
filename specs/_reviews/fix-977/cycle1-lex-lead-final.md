# Issue #977 — phonology KL-010-1 ClassName read — lex-lead cycle 1 (final)

**Verdict: GO**

## Scope

`build_phonology_inventory` now classifies untraversed phonological-rule types with `_rule_class_name(rule)` instead of `getattr(rule, "ClassName", "")`. Live LCM static wrappers that hide `ClassName` no longer skip the KL-010-1 `untraversed_rule_guids` set, so `phonology_uses_untraversed_rules` and the Move wizard notice stay aligned with the rules-inventory path in the same module (**#963** read-path parity).

## Checks

- Bounded one-line production change in the rule loop only.
- Does not change reference traversal or EXCLUDED-LOSSY warning logic.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue977_phonology_untraversed_classname_read.py \
  tests/unit/test_phonology_excluded_lossy.py -q
```