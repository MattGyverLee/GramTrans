# Issue #392 — phon-rule RHS reference drop sink — lex-lead cycle 1 (final)

## Diagnosis

Open P0/P1 without an open PR: none (#22 epic, #305 ready-for-human, #318 on #343).

Selected **#392** (P2, #138 dropped-record sink; #132 never-silent family) —
`_report_dropped_rule_ref` for `InputPOSesRC` / `ReqRuleFeatsRC` /
`ExclRuleFeatsRC` wiring failures.

When the per-run `dropped` collector is wired, unresolved or failed-to-add RHS
references already emit `DroppedItemRecord`s (feature 037). When `dropped` is
`None` and `context._dropped` is absent, the helper returned immediately — Move
could lose conditioning POS/features with no `RunReport` trace. Same shape #390
fixed for NC constraint RS `Add`.

## Resolution

- Extend `_report_dropped_rule_ref` with optional `context`; when `dropped` is
  unwired, append `Skip(DEPENDENCY_UNRESOLVED)` on `context._exec_skips`.
- Pass `context=context` from the RHS reference loop in `_phon_rule_apply_body`.

## Verification

- `tests/unit/test_037_rule_context_copy.py::test_unresolved_rule_feature_ref_reaches_exec_skips_without_drop_collector` (new)
- Full `tests/unit/test_037_rule_context_copy.py`

**Verdict: GO** — refs #392 (phon-rule RHS reference exec_skips sink).