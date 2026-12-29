# Issue #902 — text container SetIsTranslated/SetAbbreviation — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

No open P0/P1 bugs. Open labeled bugs: #319 (umbrella, ready-for-human) and #456 (misfiled FlexToolsMCP infra). Open never-silent slices #892–#900 already have `cursor/issue-*` PRs. **#900** explicitly deferred **`SetIsTranslated`** and **`_set_if`/`SetAbbreviation`** — this ticket.

## Diagnosis

`apply_texts` (FR-002) sets `SetIsTranslated` inside `texts._safe` and `SetAbbreviation` via `_set_if` (also `_safe`). When flexicon/LCM raises, only the debug log records it; Move continues with wrong container metadata and no `DroppedItemRecord` / `ctx._exec_skips` entry — same silent-loss class as #900 segment translations.

## Resolution

- Report failures from `SetIsTranslated` and `SetAbbreviation` via `_append_dropped_once_or_exec_skip` with `GrammarCategory.TEXTS`.
- Wire through existing `dropped`/`ctx` in `apply_texts`.
- Unit tests for exec_skips-only and dropped-collector paths.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue902_text_container_exec_skips.py -q
```

**Verdict: GO** — refs #138, sibling to #900.