# Issue #527 — lex-lead cycle 1 (final)

**Issue**: #527 (P2 never-silent / FR-020 exec_skips sink; stacks on **#525** / PR **#526**)  
**Related**: #359 drop-report (open PR **#360**, orthogonal — drop list when wired)

## Issue selection (lex-lead)

No open P0 bugs. Open P1 without a PR: **#22** (epic), **#305** (human-only); **#318** / **#307** already have fix PRs on the **#138** stack. Selected **#527** (new): `reversals._apply_pos_decision` losses were invisible to `_exec_skips`-only Move harnesses — same class as **#525**.

## Diagnosis

`_apply_pos_decision` funnels `apply_reference` failures through `references.append_dropped_once(dropped, …)`, which no-ops when `dropped is None`. Harnesses that wire `context._exec_skips` but omit `context._dropped` therefore omitted PartOfSpeechRA apply failures from `RunReport.extra_skips`.

A second defect (also fixed here, overlaps **#359**): `(AttributeError, TypeError)` used bare `pass`, so even a wired `dropped` list missed pythonnet binding failures.

## Resolution

- Route every `_apply_pos_decision` loss through existing `_report_reversal_drop` (from **#525**), threading `ctx` from `_apply_one_entry`.
- Replace the `AttributeError` / `TypeError` swallow with an `apply_reference failed: <ExcType>: <msg>` record (aligned with **#325** / **#346**).

## Verification

- `tests/unit/test_issue527_reversal_pos_exec_skips.py` (new)

**Verdict: GO** — refs #527 (PartOfSpeechRA exec_skips sink + #359-class drop when binding fails).