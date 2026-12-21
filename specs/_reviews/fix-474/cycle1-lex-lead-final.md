# Issue #474 — lex-lead cycle 1 (final)

## Diagnosis

Open P0/P1 without an open PR: none (#22 epic, #305 human-only; #318 on **#343**). Selected **#474** (P2, `#138` never-silent slice): `wordforms.apply_analyses` used `dropped.append` only when `WfiAnalyses.Create` failed, so callers with `dropped=None` and wired `context._exec_skips` lost analysis create failures from `RunReport.extra_skips`.

## Resolution

- Add shared dual-sink helper `_append_dropped_once_or_exec_skip` in `categories.py` (same contract as sibling **#472** / **#470** PRs).
- Route analysis create drops through it with `GrammarCategory.TEXTS`.

## Verification

- `tests/unit/test_issue474_analysis_exec_skips.py` (exec_skips-only + dropped regression)

**Verdict: GO** — refs **#474**, **#138**.