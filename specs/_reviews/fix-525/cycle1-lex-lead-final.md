# Issue #525 — lex-lead cycle 1 (final)

## Issue selection

Open **P0/P1** bugs without a dedicated open PR: none actionable (#22/#305 epics; #318/#307 on open **#343**; #331 on open **#520**; **#523** on open **#524**).

Selected newly filed **#525** (P2, `#138` never-silent slice): reversal `SensesRS` link drops lost when `dropped` is omitted but `ctx._exec_skips` is wired. Stacked on open **#368** (`fix-367`, **#361**/#367 dropped-list fixes).

## Diagnosis

**#361** / **#367** (PRs **#362** / **#368**) record sense-link losses only on the per-call `dropped` list. Harnesses that wire `RunReport.extra_skips` via `context._exec_skips` without `context._dropped` therefore miss both failed `SensesRS.Add` calls and missing-`SensesRS` collection cases — violating SC-010.

## Resolution

- Add `_report_reversal_drop` (same dual-sink as **#521**/**#523**).
- Thread `ctx` through `_link_remaining_senses` Move call sites and route **#361**/**#367** drop records through the helper.

Out of scope: `apply_reversals` outer guard (**#523**, **#524**); formless/create paths on other stacked reversal PRs.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue525_reversal_senses_exec_skips.py \
  tests/unit/test_issue361_reversal_senses_link.py \
  tests/unit/test_issue367_reversal_senses_missing_coll.py -q
```

**Verdict: GO** — closes #525.