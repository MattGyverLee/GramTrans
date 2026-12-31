# Issue #969 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bugs without an open PR:** none.
- **Open labeled bugs:** #319 / #456 `ready-for-human` (ineligible).
- **Open slice issues #947–#967:** all have open PRs #948–#968.
- **Chosen:** **#969** (P2, `#134` / `#816` sibling): `_repair_rule_input_poses` skipped rules when live `ClassName` was unreadable.

## Diagnosis

`getattr(src_rule, "ClassName", None) != "PhRegularRule"` treated hidden static `ClassName` as “not a regular rule”, so the late RHS RC repair pass never ran and missed members stayed silent.

## Resolution

- Gate on `_class_name_of(src_rule) == "PhRegularRule"` (aligned with `phonological_rules_execute_action`).
- Unit tests in `tests/unit/test_issue969_late_rule_input_poses_classname_read.py`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue969_late_rule_input_poses_classname_read.py tests/unit/test_issue816_late_input_poses_exec_skips.py tests/unit/test_issue819_late_rule_feats_exec_skips.py tests/unit/test_issue821_late_input_poses_add_readback.py -q
```

**Verdict: GO** — refs **#969**, **#134**, **#816**.