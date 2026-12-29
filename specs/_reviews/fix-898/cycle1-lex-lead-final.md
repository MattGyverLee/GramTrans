# Issue #898 — lex-lead cycle 1 (final)

## Diagnosis

Open P0/P1 without an open PR: none (#319/#456 ready-for-human). **#896** / PR **#897** covers WfiGloss SetForm; morph-bundle **SetForm** in `apply_morph_bundles` still used `texts._safe`, so exec_skips-only harnesses missed multistring form write failures (#138 / #476 sibling).

## Resolution

- Add `_apply_morph_bundle_set_form` routing SetForm failures through `_append_dropped_once_or_exec_skip` (`GrammarCategory.TEXTS`).
- Unit tests: `tests/unit/test_issue898_morph_setform_exec_skips.py`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue898_morph_setform_exec_skips.py tests/unit/test_issue476_morph_bundle_exec_skips.py -q
```

**Verdict: GO** — refs **#898**, **#138**.