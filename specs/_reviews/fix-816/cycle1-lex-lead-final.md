# Issue #816 — lex-lead cycle 1 (final)

## Verdict: GO

Bounded #138/#134 slice: `_repair_rule_input_poses` now calls `_report_dropped_rule_ref` when `_resolve_rule_rc_item` returns `None` and the target RHS still lacks that member, so `context._dropped` → `context._exec_skips` precedence matches create-time phon-rule RHS reporting.

## Verification

```
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue816_late_input_poses_exec_skips.py -q
```