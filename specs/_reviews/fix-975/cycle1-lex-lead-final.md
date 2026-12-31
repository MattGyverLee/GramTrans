# Issue #975 — compound MSA owner_kind ClassName read — lex-lead cycle 1 (final)

**Verdict: GO**

## Scope

`_repair_template_and_rule_refs` compound leg now sets `owner_kind` on late owned-MSA `PartOfSpeechRA` misses via `_class_name_of(s_msa)` instead of `getattr(s_msa, "ClassName", None)`. Live LCM static wrappers that hide `ClassName` no longer mis-label drops/exec_skips as generic `MoMorphSynAnalysis` when a concrete MSA subclass is known (**#973** read-path parity).

## Checks

- Bounded one-line production change on the compound POS wiring only.
- Does not alter `_set_ref_if_null` read-back semantics (#831).

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue975_compound_msa_owner_kind_classname_read.py \
  tests/unit/test_issue814_late_set_ref_exec_skips.py \
  tests/unit/test_issue831_late_set_ref_readback.py -q
```