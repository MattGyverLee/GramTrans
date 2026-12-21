# Issue #414 — scalar supplemental-field exec_skips sink — lex-lead cycle 1 (final)

## Issue selection

No open **P0** bugs. Open **P1** without a PR: **#318** / **#307** (covered by open **#343**), **#305** and **#22** (ready-for-human). Filed and fixed new **P2** **#414** — **#138** dropped-record sink for issue **#135** `Lib/scalar_fields.py` supplemental copies (distinct from open **#408**–**#413** owned/MsEnv/APR slices).

## Diagnosis

`copy_supplemental_fields` reported field losses only through `categories._append_dropped_once`, which requires a wired `dropped` list. Harnesses that wire only `context._exec_skips` lost those failures from `RunReport.extra_skips`. `_copy_supplemental_scalars_ctx` also allocated a throwaway `dropped=[]` when `context._dropped` was absent, discarding reports instead of reaching `exec_skips`.

## Resolution

- Add `_report_scalar_drop` / `_skip_category_for_scalar` — drop list when wired, else one `Skip(DEPENDENCY_UNRESOLVED)` on `ctx._exec_skips`.
- Thread optional `ctx` from categories, owned, and texts call sites; stop synthesizing ephemeral drop lists in `_copy_supplemental_scalars_ctx` / `_copy_fs_gloss_fields`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue414_scalar_exec_skips.py tests/unit/test_issue135_scalar_fields.py -q
```

**Verdict: GO** — refs #414, #138, #135 (host-free unit tests).