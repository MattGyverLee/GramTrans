# Issue #665 — phon-rule ADD preflight GUID-collision sink — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22 epic, #305 ready-for-human).
- **#138 exec_skips train:** issues **#577–#663** already have open `cursor/issue-N` PRs.
- **Filed and fixed:** **#665** (P2, **#138** never-silent) — `phonological_rules_execute_action` ADD path raised `RuntimeError` on issue **#47** preflight refusal instead of sinking to `context._exec_skips`. UPDATE `structural_rebuild` already used `_report_guid_collision_blocked` (**#398**).

## Diagnosis

Exec-skips-only harnesses could not record a refusal to create a `PhRegularRule` whose owned tree would collide with unreusable target GUIDs. The ADD path aborted the leaf with `RuntimeError` while the rebuild path emitted `Skip(DEPENDENCY_UNRESOLVED)`.

## Resolution

- On preflight `problems`, call `_report_guid_collision_blocked` with `context._dropped` and append the returned `Skip` to `context._exec_skips` when wired.
- Return `ActionOutcome.skipped(..., recorded=True)` when either sink is wired; do not call `_create_with_guid`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue665_phon_rule_add_preflight_exec_skips.py -q
```

**Verdict: GO** — closes **#665**; refs **#138**, **#398**, **#47**.