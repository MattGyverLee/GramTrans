# Issue #819 — lex-lead cycle 1 (final)

**Verdict: GO**

## Scope

Generalize `_repair_rule_input_poses` to all `_RULE_RC_ATTRS` so late repair wires `ReqRuleFeatsRC` / `ExclRuleFeatsRC` the same way as `InputPOSesRC`. Unresolved members still absent on the target RHS use `_report_dropped_rule_ref(..., context=context)` (#816 contract).

## Checks

- Bounded: single loop over existing attrs; no create-path change.
- Dual sink: `dropped` when wired, else `PHONOLOGICAL_RULES` on `_exec_skips`.
- Stale-drop retraction unchanged per attr.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue819_late_rule_feats_exec_skips.py \
  tests/unit/test_issue134_med_ref_repair.py -q
```