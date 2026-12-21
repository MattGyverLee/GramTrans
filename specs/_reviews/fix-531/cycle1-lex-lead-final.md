# Issue #531 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 without an open PR:** none (#318/#307 have open PR **#343**; #305/#22 are human-only).
- **Chosen:** **#531** (P2, filed this run) — `reversals._resolve_sense_links` plan-time partial `SensesRS` drops invisible to `ctx._exec_skips` harnesses. Stacks on **#529** / PR **#530**.

## Diagnosis

During `plan_reversals`, `_build_entry_decision` calls `_resolve_sense_links` for FR-008 partial-member policy. Non-copied senses appended `DroppedItemRecord` rows only to the per-call `dropped` list. After **#529** routed index WS and `ReversalForm` alt gates through `_report_reversal_drop`, this plan-time path was the remaining reversal Preview gap on the **#525** stack: harnesses wiring `RunReport.extra_skips` via `context._exec_skips` but omitting `dropped` lost partial-member losses while Preview still planned the entry.

## Resolution

- Add optional `ctx` to `_resolve_sense_links`; route each partial-member record through `_report_reversal_drop(dropped, ctx, record)` instead of bare `dropped.append`.
- Thread `ctx` from `_build_entry_decision`.
- Host-free tests in `tests/unit/test_issue531_reversal_plan_sense_exec_skips.py`.

No semantic change when a drop collector is present and `ctx._exec_skips` is not wired.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue531_reversal_plan_sense_exec_skips.py \
  tests/unit/test_issue529_reversal_plan_exec_skips.py -q
```

**Verdict: GO** — fixes #531, refs #138 / FR-008.