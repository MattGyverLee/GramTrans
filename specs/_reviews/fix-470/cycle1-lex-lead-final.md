# Issue #470 — lex-lead cycle 1 (final)

## Diagnosis

Open P0/P1 without an open PR: none (#22 epic, #305 human-only; #318 on **#343**). Selected **#470** (P2, `#138` never-silent slice): `wordforms.apply_alignment` used `dropped.append` only, so callers with `dropped=None` and wired `context._exec_skips` lost unresolved `AnalysesRS` token reporting.

## Resolution

- Add shared dual-sink helper `_append_dropped_once_or_exec_skip` in `categories.py` (same contract as sibling **#468** / **#380** PRs).
- Route alignment token drops through it with `GrammarCategory.TEXTS`.

## Verification

- `tests/unit/test_issue470_alignment_exec_skips.py` (exec_skips-only + dropped regression)

**Verdict: GO** — refs **#470**, **#138**.