# Issue #390 — phon-rule NC constraint RS exec_skips sink — lex-lead cycle 1 (final)

## Diagnosis

**Issue selection:** No open **P0/P1** bugs lack a dedicated open PR (#22 epic; #305 human-only; #318/#307 on open **#343**). Selected **P2** **#390** — dropped-record sink for `PhSimpleContextNC.PlusConstrRS` / `MinusConstrRS` `Add` failures (child of #138 / #132).

PR #262 wired `_report_dropped_nc_constraint_rs` to append `DroppedItemRecord` when `context._dropped` is present. When the collector is `None`, the reporter returned immediately, so unit fakes and any caller omitting `_dropped` got log-only behavior while Preview could still show constraint wiring intent — the same shape #386 closes for affix-template slot Adds via `context._exec_skips`.

## Resolution

- Extend `_report_dropped_nc_constraint_rs` with optional `context`; when `dropped` is absent but `context._exec_skips` is wired, append one `Skip(DEPENDENCY_UNRESOLVED)` naming the rule, RS attribute, and constraint GUID.
- Pass `context` from the NC wiring loop in `_phon_rule_apply_body`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_037_rule_context_copy.py::test_nc_plus_constr_rs_add_failure_emits_drop tests/unit/test_037_rule_context_copy.py::test_nc_plus_constr_rs_add_failure_emits_exec_skip_without_dropped -q
```

**Verdict: GO** — refs #390 (closes on merge).