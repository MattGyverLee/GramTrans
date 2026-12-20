# Issue #516 — lex-lead cycle 1 (plan-time text scalar read failures)

## Issue selection

Open **P0/P1** without an open PR: none (#22 epic; #318/#307 on open **#343**; #305 ready-for-human). Selected new **P2** slice **#516** on the text exec_skips stack (after **#514**) — `plan_texts` swallowed `GetName` / `GetAbbreviation` / `GetSource` / `GetIsTranslated` and `ContentsOA` read failures during Preview (#138 never-silent).

## Diagnosis

`plan_texts` used `_best_str`, which maps accessor exceptions to `""`, and swallowed `GetIsTranslated` as `None`, with no `DroppedItemRecord` and no `Skip` on `context._exec_skips`. A failed `GetName` is especially misleading: the plan treats the text as untitled and can choose the wrong disposition path while Preview omits the read failure.

## Resolution

- Add `_plan_best_str`, `_plan_is_translated`, and `_report_plan_scalar_failure` to route each plan-time scalar read failure through `_append_dropped_once_or_exec_skip` (`GrammarCategory.TEXTS`, fields `Name`, `Abbreviation`, `Source`, `IsTranslated`, `ContentsOA`).
- Move-phase `_best_str` unchanged (apply path already reports via other channels on separate stacked PRs).

## Verification

- `tests/unit/test_issue516_text_scalar_plan_exec_skips.py` (5 cases)

**Verdict: GO** — refs #516 (plan-time text scalar reads never-silent).