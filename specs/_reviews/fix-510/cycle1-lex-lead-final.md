# Issue #510 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bug lacks an open PR with unfixed code on `main` (#318/#307 on **#343**; text chain **#508** on **#509**). Selected **P2** **#510**: remaining plan-time never-silent gap in `texts._source_text_tags` / `TagsOC` read failures.

## Diagnosis

On the stacked text exec_skips chain (#504 segment tag decide, #508 notes read), `_source_text_tags` still swallowed duck `text.tags`, `GetContents`, and `TagsOC` enumeration failures without `_append_dropped_once_or_exec_skip`. Preview therefore planned no text-markup tags with no `RunReport.extra_skips` line when the harness wires `ctx._exec_skips` only.

## Resolution review

- Thread `dropped`/`ctx`/`text_guid`/`text_label` from `plan_texts` through `_tags_by_begin_segment`.
- On each read failure: log warning, one `DroppedItemRecord` / `Skip` with `GrammarCategory.TEXTS`, return `[]`.
- Successful empty tag inventory unchanged.
- `tests/unit/test_issue510_text_tags_plan_exec_skips.py` covers exec_skips-only and dropped-collector paths.

## Verdict

**GO** — host-free unit tests sufficient; no live Target gate for this read-only plan path.