# fix-420 MoAdhocProhibGr MembersOC exec_skips sink — lex-lead cycle 1 (final)

## Diagnosis

**Issue selection:** No open **P0/P1** bugs lack a dedicated open PR (#318/#307 on open **#343**; **#22** epic; **#305** human-only; **#331** on **#520**). Selected **#420** (P2, **#138** / **#132** never-silent follow-up, sibling to **#418**).

After **#418** / PR **#419**, adhoc First*/Rest* wiring routes through `_report_adhoc_drop`, but the **MoAdhocProhibGr** `MembersOC.Add` re-parent loop still used `if dropped is not None: _append_dropped_once(...)`. Harnesses that wire `context._exec_skips` but omit the per-run `dropped` list therefore miss re-parent failures on the run report.

## Resolution

- Route the existing `MembersOC` `DroppedItemRecord` through `_report_adhoc_drop(..., ctx=context)` in `adhoc_compound_rules_execute_action` (T011 block).

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue420_adhoc_gr_membersoc_exec_skips.py \
  tests/unit/test_issue418_adhoc_exec_skips.py \
  tests/unit/test_issue132_adhoc_unresolved_ref.py -q
```

**Verdict: GO** — refs **#420** / **#138**; stacked on **#418** (**#419**).