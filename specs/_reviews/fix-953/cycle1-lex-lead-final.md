# Issue #953 — lex-lead cycle 1 (final)

## Issue selection

Open **P0/P1** bugs without PR: none. Open labeled **P2** bugs (#319, #456) are `ready-for-human`. Filed new **P2** slice **#953** — `wordforms._resolve_by_guid` `expect_class` bypass when `ClassName` is unreadable (033 / #951 sibling).

## Diagnosis

Inner `_typed` used `getattr(obj, "ClassName", None) is None` as the offline-fake fast path. Live LCM objects with unreadable or non-`str` `ClassName` took the same branch and skipped `expect_class`, reviving the GUID/class confusion guard regression from feature 033.

## Resolution

- Catch `ClassName` read exceptions → non-match + warning.
- Non-`str` `ClassName` on `_is_dotnet_object` → non-match; keep duck-fake tolerance.
- Unit tests in `tests/unit/test_issue953_resolve_by_guid_classname_read.py`.

**Verdict: GO** — refs #953.