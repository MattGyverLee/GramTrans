# Issue #480 — lex-lead cycle 1 (final)

## Diagnosis

**Issue selection:** No open **P0/P1** bugs without an open PR (**#22** epic, **#305** human-only, **#318**/**#307** on open **#343**). Filed **#480** (P2, **#138** never-silent slice) — **`wordforms._apply_category`** emits Move-time CategoryRA losses only through `dropped.append`, so harnesses with wired `context._exec_skips` and `dropped=None` lose unresolved planned LINK, UPDATE merge failure, and `SetCategory` failure from `RunReport.extra_skips` (distinct from **#468** Preview `resolve_or_report_category`).

## Resolution

- Shared `_append_dropped_once_or_exec_skip` on `categories` (same contract as sibling **#474**/**#478** branches).
- `_report_category_drop` routes all three Move CategoryRA failure records through it; thread `ctx` from `apply_analyses`.

## Verification

- `tests/unit/test_issue480_apply_category_exec_skips.py` (new)
- Regression: `tests/unit/test_issue146_planned_link_guards.py`, `tests/unit/test_issue168_wordform_category_cast.py`

**Verdict: GO** — refs #480.