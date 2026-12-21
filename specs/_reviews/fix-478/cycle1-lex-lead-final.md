# Issue #478 — lex-lead cycle 1 (final)

## Diagnosis

**Issue selection:** No open **P0/P1** bugs without an open PR (**#22** epic, **#305** human-only, **#318**/**#307** on open **#343**). Selected **#478** (P2, **#138** never-silent slice) — **`wordforms._find_or_create_wordform`** loses unmappable-form drops when `dropped` is unwired and never reported **wordform create** failures at all (`_texts._safe` returning `None`).

`apply_analyses` skips the whole analysis when find-or-create returns `None`, so harnesses that wire only `context._exec_skips` show no `RunReport.extra_skips` line for either failure mode.

## Resolution

- Added shared `_append_dropped_once_or_exec_skip` on `categories` (same contract as **#474**/**#476** branches).
- Route unmappable-form and new explicit create-failure drops through it; thread `ctx` into `_find_or_create_wordform`.

## Verification

- `tests/unit/test_issue478_wordform_exec_skips.py` (new)

**Verdict: GO** — refs #478.