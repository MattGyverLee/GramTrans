# Issue #504 — lex-lead cycle 1 (plan-time segment tag decide failures)

## Issue selection

Open **P0/P1** without an open PR: none (#22 epic; #318/#307 on open **#343**). Selected new **P2** slice **#504** on the text exec_skips stack (after **#502**) — `_decide_segment_tags` bare `except Exception` around `decide_reference` with no drop/exec_skip sink (#138 never-silent).

## Diagnosis

`texts._decide_segment_tags` swallowed resolver exceptions during Preview/plan. Move with `context._exec_skips` but no `dropped` list therefore omitted those tag-plan losses from `RunReport.extra_skips`, and even a wired `dropped` list received nothing on the exception path.

## Resolution

- Thread optional `ctx` from `_walk_paragraphs` into `_decide_segment_tags`.
- On `decide_reference` failure: log, then `_append_dropped_once_or_exec_skip` with `GrammarCategory.TEXTS` (mirror `_decide_genres` / #502).

## Verification

- `tests/unit/test_issue504_segment_tag_plan_exec_skips.py` (3 cases)

**Verdict: GO** — refs #504 (plan-time segment tag never-silent).