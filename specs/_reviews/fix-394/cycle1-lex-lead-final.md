# Issue #394 — phon-rule RHS build drop sink — lex-lead cycle 1 (final)

## Diagnosis

Open P0/P1 without an open PR: none (#22 epic, #305 ready-for-human, #318 on open #343).

Selected **#394** (P2, #138 dropped-record sink; #132 never-silent family) —
`_report_dropped_rhs` when a single `PhSegRuleRHS` fails inside the T120
per-item guard.

When `context._dropped` / the per-call `dropped` list is wired, a failed RHS
already emits `DroppedItemRecord`. When both are absent, the helper returned
immediately — Move could lose one or more right-hand sides with no
`RunReport.extra_skips` line. Same shape #390 fixed for NC constraint RS `Add`
and #392 for RHS reference collections.

## Resolution

- Extend `_report_dropped_rhs` with optional `context`; when `dropped` is
  unwired, append `Skip(DEPENDENCY_UNRESOLVED)` on `context._exec_skips`.
- Pass `context=context` from the RHS loop exception handler in
  `_phon_rule_apply_body`.

## Verification

- `tests/unit/test_038_t120_rhs_partial_loss.py::test_report_dropped_rhs_emits_exec_skip_without_drop_collector` (new)
- Full `tests/unit/test_038_t120_rhs_partial_loss.py`

**Verdict: GO** — refs #394 (phon-rule RHS build exec_skips sink).