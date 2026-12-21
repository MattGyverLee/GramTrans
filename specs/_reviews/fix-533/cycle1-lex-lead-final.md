# Issue #533 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 without an open PR:** none (#318/#307 on open PR **#343**; #305/#22 human-only).
- **Chosen:** **#533** (P2, filed this run) — `reversals._decide_reversal_category` plan-time `PartOfSpeechRA` list-absent guard invisible to `ctx._exec_skips` harnesses. Stacks on **#531** / PR **#532**.

## Diagnosis

During `plan_reversals`, `_build_entry_decision` calls `_decide_reversal_category`. When the target reversal index has no `PartsOfSpeechOA` (or the index is to-create), the guard built a `DroppedItemRecord` with reason `target reversal category list absent` but only called `references.append_dropped_once(dropped, record)`. After **#531** routed partial `SensesRS` members through `_report_reversal_drop`, this category guard was the remaining reversal Preview gap on the **#525** stack for exec_skips-only harnesses.

## Resolution

- Add optional `ctx` to `_decide_reversal_category`; route the list-absent guard through `_report_reversal_drop(dropped, ctx, record)`.
- Thread `ctx` from `_build_entry_decision`.
- Host-free tests in `tests/unit/test_issue533_reversal_plan_pos_exec_skips.py`.

No semantic change when a drop collector is present and `ctx._exec_skips` is not wired. Move-time `PartOfSpeechRA` apply failures remain covered by **#527**.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue533_reversal_plan_pos_exec_skips.py \
  tests/unit/test_issue531_reversal_plan_sense_exec_skips.py -q
```

**Verdict: GO** — fixes #533, refs #138 / FR-008.