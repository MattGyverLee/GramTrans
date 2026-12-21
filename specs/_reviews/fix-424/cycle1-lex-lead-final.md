# Issue #424 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bugs lack an open PR with unfixed code on `main` (#318/#307 on open #343; #22 epic; #305 human-only). **#422** (TargetsRS Add/rebuild exec_skips) already has open **#423**. Selected newly filed **#424** — the remaining lexical-relation evaluation drops (`_evaluate_lexical_relation` structural gates, type-not-found, partial-member reports) that still only reached a wired `dropped` list.

## Diagnosis

`_append_type_not_found` and five `_append_dropped_once` sites in `_evaluate_lexical_relation` reported relation losses only when callers passed a `dropped` collector. Host-free harnesses that wire `context._exec_skips` but omit `dropped` lost those failures from `RunReport.extra_skips` (#138 visibility gap). The upfront `dropped[:]=` retraction assumed `dropped` was always a list; guarded for `dropped is None`.

## Resolution

- Add `_report_lex_rel_drop` (dual sink: `dropped` when wired, else `Skip` on `ctx._exec_skips`, category `STEMS`, matching **#422**/**#378**).
- Route `_append_type_not_found` and all evaluation-path LexReference/LexRefType drops through it; thread `ctx` into `_append_type_not_found`.
- Host-free tests: `tests/unit/test_issue424_lexrel_eval_exec_skips.py`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue424_lexrel_eval_exec_skips.py -q
```

**NOT live-verified** (host-free unit tests only).

**Verdict: GO** — closes #424, refs #138.