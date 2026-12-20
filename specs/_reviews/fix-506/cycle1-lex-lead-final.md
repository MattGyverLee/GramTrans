# Issue #506 — lex-lead cycle 1 (plan-time paragraph/segment enumeration)

## Issue selection

Open **P0/P1** without an open PR: none (#22 epic, #305 human-only; #318/#307 on open **#343**). Selected new **P2** slice **#506** on the text exec_skips stack (after **#504**) — `_walk_paragraphs` bare `except Exception` around paragraph and segment enumeration with no drop/exec_skip sink (#138 never-silent).

## Diagnosis

When `GetParagraphs` and the `Paragraphs.GetAll` fallback both fail, Preview planned an empty structure with no explanation. Per-paragraph `Segments.GetAll` failures similarly dropped all segments for that paragraph silently. Move with `context._exec_skips` and no `dropped` list omitted these losses from `RunReport.extra_skips`.

## Resolution

- Distinguish read failures from legitimate empty lists; report only when enumeration raises (after fallback for paragraphs).
- Route reports through `_append_dropped_once_or_exec_skip` with `GrammarCategory.TEXTS` (mirror #502/#504).
- On unrecoverable paragraph-list failure, return early with empty `ParagraphPlan` tuple.

## Verification

- `tests/unit/test_issue506_paragraph_walk_plan_exec_skips.py` (4 cases)

**Verdict: GO** — refs #506 (plan-time structure-walk never-silent).