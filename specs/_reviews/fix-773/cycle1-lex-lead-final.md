# Issue #773 — GUID-collision throwaway drop sink — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** without an open PR (#22 epic; #305 human-only). Throwaway `dropped=[]` train (**#715–#771**) each has an open `cursor/issue-*` PR. Filed and fixed **#773** — `_report_guid_collision_blocked` on the UPDATE `structural_rebuild` path (follow-up to closed **#398**).

## Diagnosis

`_report_guid_collision_blocked` used `if dropped is not None` before `context._exec_skips`. Harnesses that pass a throwaway `dropped=[]` while wiring `RunReport.extra_skips` through `context._exec_skips` recorded the issue #47 preflight refusal on a discarded list and returned `None`, so `_execute_phon_rule_structural_update` folded no `Skip` into `extra_skips`.

## Resolution

- Sink precedence on `_report_guid_collision_blocked`: `context._dropped` → `context._exec_skips` → local `dropped` → returned `Skip`.
- Thread optional `context` through `_execute_phon_rule_structural_update` and `_execute_update_semantic` (`execute` passes `plan.context`).
- Host-free tests: `tests/unit/test_issue773_guid_collision_throwaway_exec_skips.py`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue773_guid_collision_throwaway_exec_skips.py tests/unit/test_issue398_guid_collision_skip.py -q
```

**NOT live-verified** (host-free unit tests only).

**Verdict: GO** — closes #773; refs #138 / #398.