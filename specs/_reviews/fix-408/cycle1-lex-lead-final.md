# Issue #408 — owned collection exec_skips sink — lex-lead cycle 1 (final)

## Issue selection

No open **P0** bugs. Open **P1** without a dedicated unfixed PR: **#318** / **#307** (covered by open **#343**), **#305** and **#22** (ready-for-human). Filed and fixed new **P2** **#408** — **#138** dropped-record sink for `Lib/owned.py` collection write failures and unresolved environment / inflection-class members (distinct from open **#407** MsEnv-only slice).

## Diagnosis

`_drop_failed_write` (#316) and the unresolved-member report paths for `PhoneEnvRC`, `PositionRS`, and `InflectionClassesRC` appended `DroppedItemRecord` rows only through `_append_dropped`, which requires a wired `dropped` list. Harnesses that wire only `context._exec_skips` therefore lost those failures from `RunReport.extra_skips` — the same **#138** visibility gap closed for MSA (#402) and MsEnv (#406).

## Resolution

- Add `_append_owned_drop` / `_skip_category_for_owned` — drop list when wired, else one `Skip(DEPENDENCY_UNRESOLVED)` on `ctx._exec_skips`.
- Route `_drop_failed_write`, unresolved env/class drops, and `_link_resolved_item` failures through it; thread `ctx` on Move legs.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue408_owned_exec_skips.py tests/unit/test_issue316_failed_links_reported.py -q
```

**Verdict: GO** — refs #408, #138, #316 (host-free unit tests).