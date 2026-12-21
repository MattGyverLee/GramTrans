# Issue #444 — example translation exec_skips sink — lex-lead cycle 1 (final)

**Verdict: GO**

## Issue selection

No open **P0/P1** bugs lack an unfixed open PR on `main` (**#318**/**#307** on open **#343**; **#22** epic; **#305** human-only). Filed and fixed new **P2** **#444** — **#138**/**#318** visibility gap for example translation `DroppedItemRecord` paths that still called `_append_dropped` directly (sibling to open **#408** allomorph/env collection sink).

## Diagnosis

`_report_missing_translation_types` and `_report_example_translations_not_copied` append FR-010 rows only when the per-run `dropped` list is wired. Host-free Move fakes that thread `context._exec_skips` without `_dropped` lost untyped / not-copied translation reconciliations from `RunReport.extra_skips` — same Preview-vs-Move sink **#138** documents.

## Resolution

- Add `_append_owned_report`: prefer `dropped`, else `Skip(DEPENDENCY_UNRESOLVED)` on `ctx._exec_skips` (`GrammarCategory.SENSE`).
- Route both #318 reconciliation helpers through it; thread `ctx` from `_copy_one_owned_child` and Preview planning.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue444_example_translation_exec_skips.py \
  tests/unit/test_issue318_untyped_example_translations.py -q
```

NOT live-verified (host-free unit tests only).

Closes #444. Refs #138, #318.