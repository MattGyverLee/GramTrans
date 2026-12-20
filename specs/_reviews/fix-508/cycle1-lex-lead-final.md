# Issue #508 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bug lacks an open PR with unfixed code on `main` (#318/#307 on **#343**; text chain **#506** on **#507**). Selected **P2** **#508**: remaining plan-time never-silent gap in `texts._capture_notes` (`GetNotes` read failures).

## Diagnosis

On the stacked text exec_skips chain (#500 → #506), `_capture_notes` still swallowed `Segments.GetNotes` exceptions without `_append_dropped_once_or_exec_skip`. Preview therefore omits notes for that segment with no `RunReport.extra_skips` line when the harness wires `ctx._exec_skips` only.

## Resolution review

- Mirrors #506 segment-enumeration reporting: log warning, one `DroppedItemRecord` / `Skip` with `GrammarCategory.TEXTS`, return empty notes tuple.
- Empty successful reads unchanged.
- `tests/unit/test_issue508_notes_plan_exec_skips.py` covers exec_skips-only and dropped-collector paths.

## Verdict

**GO** — host-free unit tests sufficient; no live Target gate for this read-only plan path.