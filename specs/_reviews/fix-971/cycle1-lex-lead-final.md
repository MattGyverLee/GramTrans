# Issue #971 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bugs without an open PR:** none.
- **Open labeled bugs:** #319 / #456 `ready-for-human` (ineligible).
- **Open slice issues #947–#969:** all have open PRs #948–#970.
- **Chosen:** **#971** (P2, `#134` / `#808` sibling): `_repair_adhoc_prohib_refs` skipped rules when live `ClassName` was unreadable.

## Diagnosis

`getattr(src_rule, "ClassName", None)` outside the adhoc-prohib class tuple treated hidden static `ClassName` as “not an adhoc prohibition”, so the late member-chain repair pass never ran and missed members stayed silent.

## Resolution

- Resolve class with `_class_name_of(src_rule)` before the allowlist gate (aligned with **#969** / `phonological_rules_execute_action`).
- Unit tests in `tests/unit/test_issue971_adhoc_prohib_refs_classname_read.py`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue971_adhoc_prohib_refs_classname_read.py tests/unit/test_issue808_adhoc_late_repair_exec_skips.py tests/unit/test_issue134_late_rule_refs.py tests/unit/test_issue825_adhoc_late_rest_insert_readback.py -q
```

**Verdict: GO** — refs **#971**, **#134**, **#808**.