# Issue #514 — lex-lead cycle 1 (plan-time target disposition read failures)

## Issue selection

Open **P0/P1** without an open PR: none (#22 epic; #318/#307 on open **#343**; #305 ready-for-human). Selected new **P2** slice **#514** on the text exec_skips stack (after **#512**) — `_text_disposition` / `plan_texts` swallowed target `Texts.GetAll` and `Find(title)` failures during Preview (#138 never-silent).

## Diagnosis

`plan_texts` called `_text_disposition` per source text. Target-side `GetAll` failures became `all_targets = []` and `Find` failures became `match = None`, with no `DroppedItemRecord` and no `Skip` on `context._exec_skips`. Preview could show CREATE for texts that already exist on the target while Move’s report omitted the read failure.

## Resolution

- `plan_texts` pre-loads the target text inventory once; a `GetAll` failure emits one `_append_dropped_once_or_exec_skip` (`GrammarCategory.TEXTS`, field `TextsOC`) before building plans.
- `_text_disposition` accepts pre-loaded `all_targets`, plus optional `dropped`/`ctx`; per-text `Find` failures log and emit one drop/skip (field `Find`).
- Guard `#192` text-guid stamping when `dropped is None` (exec_skips-only Preview path).

## Verification

- `tests/unit/test_issue514_text_disposition_plan_exec_skips.py` (5 cases)

**Verdict: GO** — refs #514 (plan-time target disposition never-silent).