# Issue #564 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bugs without an open PR:** none actionable (#22 epic, #305 human-only).
- **Chosen:** **#564** (P2, `#138` never-silent slice): `MoAdhocProhibGr` `MembersOC` walk swallowed unreadable child GUIDs and unresolved children when only `context._exec_skips` was wired.

## Diagnosis

The group re-parent loop wrapped `MembersOC` enumeration in `except (AttributeError, TypeError): pass`. Children with unreadable GUIDs or no target match were skipped without `_report_adhoc_drop`, unlike `MoAlloAdhocProhib` / `MoMorphAdhocProhib` tail members.

Also removed a duplicate `_report_adhoc_drop` definition accidentally introduced during the exec_skips sweep (second definition shadowed the `#418/#420` helper).

## Resolution

- Per-child `ICmObject` GUID read with `_report_adhoc_drop(..., ctx=context)` on failure; `continue` remaining members.
- Unresolved children route through `_report_adhoc_unresolved_member` (dual sink).
- Delete duplicate `_report_adhoc_drop`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue564_adhoc_group_member_exec_skips.py tests/unit/test_issue420_adhoc_group_exec_skips.py -q
```

**Verdict: GO** — refs **#564**, **#138**.