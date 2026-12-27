# fix-771 cycle 1 — lex-lead final

**Verdict: GO**

## Scope

Bounded **#138** slice: `categories._report_lex_ref_type_members_unreadable` sink precedence matches **#769** / **#767** — `context._dropped` → `context._exec_skips` → local `dropped`, so throwaway `dropped=[]` on harness paths no longer hides MembersOC-unreadable losses surfaced by **#378**.

## Checks

- Production lexical-relation sweep unchanged when `context._dropped` is wired on live `execute()`.
- Host-free unit tests cover throwaway-list + exec_skips-only wiring; existing **#378** regressions unchanged.

## Risks

None beyond existing lexical-relation reporting posture (no new transfer surface).