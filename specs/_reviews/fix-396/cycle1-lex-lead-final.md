# Issue #396 — phon-rule StrucDescOS cell drop sink — lex-lead cycle 1 (final)

## Diagnosis

Open P0/P1 without an open PR: none (#22 epic, #305 ready-for-human, #318 on open #343).

Selected **#396** (P2, #138 dropped-record sink; #132 never-silent family) —
`_report_dropped_struc_desc_cell` when a `StrucDescOS` context cell fails inside
the T120 per-cell guard (upstream of the RHS loop).

When `context._dropped` / the per-call `dropped` list is wired, a failed cell
already emits `DroppedItemRecord`. When both are absent, the helper returned
immediately — Move could lose an entire rule's right-hand side tree with no
`RunReport.extra_skips` line. T124 measured 14 rule aborts at this site as the
`PhSegRuleRHS` shortfall. Same shape #390 / #392 / #394 fix for sibling reporters.

## Resolution

- Extend `_report_dropped_struc_desc_cell` with optional `context`; when `dropped` is
  unwired, append `Skip(DEPENDENCY_UNRESOLVED)` on `context._exec_skips`.
- Pass `context=context` from the StrucDescOS loop exception handler in
  `_phon_rule_apply_body`.

## Verification

- `tests/unit/test_038_t120b_natural_key_referent_resolution.py::test_struc_desc_reporter_emits_exec_skip_without_drop_collector` (new)
- Full `tests/unit/test_038_t120b_natural_key_referent_resolution.py`
- `tests/unit/test_038_t120_rhs_partial_loss.py` (regression)

**Verdict: GO** — refs #396 (phon-rule StrucDescOS exec_skips sink).