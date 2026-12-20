# Issue #484 — lex-lead cycle 1 (final)

## Diagnosis

Open P0/P1 without an open PR: none (#22 epic, #305 human-only; #318 on **#343**). Selected **#484** (P2, `#138` never-silent slice): `wordforms._wire_ref` reported morph-bundle reference setter failures only when `dropped is not None`, so callers with `dropped=None` and wired `context._exec_skips` lost `BUNDLE_REF_SET_FAILED_REASON` losses from `RunReport.extra_skips` (issue **#168** Move-time reporting already existed for the `dropped` path).

## Resolution

- Add shared dual-sink helper `_append_dropped_once_or_exec_skip` in `categories.py` (same contract as sibling **#476** / **#472** PRs).
- Route `_wire_ref` setter-failure drops through it with `GrammarCategory.TEXTS`; pass `ctx` from `apply_morph_bundles`.

## Verification

- `tests/unit/test_issue484_morph_bundle_wire_exec_skips.py` (exec_skips-only + dropped regression)
- `tests/unit/test_issue168_wordform_category_cast.py::test_bundle_ref_set_failure_is_reported` (unchanged dropped behaviour)

**Verdict: GO** — refs **#484**, **#138**.