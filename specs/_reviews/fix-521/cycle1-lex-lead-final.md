# Issue #521 — lex-lead cycle 1 (final)

## Issue selection

Open P0/P1 bugs without an open PR: none actionable (#22/#305 epics; #318/#307 on open **#343**).

Selected newly filed **#521** (P2, `#138` never-silent slice): formless reversal entry drops lost when `dropped` is omitted but `ctx._exec_skips` is wired. Stacked on open **#519** (`fix-518`).

## Diagnosis

`_report_formless_entry` and the formless branch of `_create_sub_entry` always called `dropped.append(...)`. Preview/Move harnesses that wire `RunReport.extra_skips` via `context._exec_skips` but omit `context._dropped` therefore reported nothing for entries with no `ReversalForm` alt — violating SC-010 while Preview still planned a to-create entry (**#188** index-creation guard depends on this drop being visible).

## Resolution

- `_report_reversal_drop` / `_formless_drop_record` dual-sink helper (prefer `ctx._dropped`, else `ctx._exec_skips`, else parameter `dropped`).
- Thread `ctx` through `_report_formless_entry`, `_create_top_level_entry`, `_create_sub_entry`, and `_apply_one_entry` call sites.

Out of scope: `_set_reversal_form_alt` write failures (**#436**, open **#437**).

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue521_reversal_formless_exec_skips.py -q
PYTHONPATH=src python3 -m pytest tests/unit/test_reversal_category_resolve.py -k formless -q
```

**Verdict: GO** — closes #521.