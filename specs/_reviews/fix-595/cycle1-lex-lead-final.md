# Issue #595 — affix template MorphRules sync — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22/#305 human-scale; phonology Carrier B slices #577–#593 each on open PR #578–#594).
- **Filed and fixed:** **#595** (P2, **#138** never-silent) — `affix_templates_execute_action` swallowed `MorphRules` sync when `context._dropped` was unwired but `context._exec_skips` was wired (#569 fixed adhoc rules; open **#589** covers Carrier B only on this path).

## Diagnosis

After GUID-preserving create, bare `except (AttributeError, TypeError): pass` around flexicon morph-rule sync on affix templates left hollow templates with no `DroppedItemRecord` and no `Skip` on exec-skips-only harnesses.

## Resolution

- Hoist `dropped = getattr(context, "_dropped", None)` before sync.
- On sync failure, `_report_affix_template_drop` with `field_name="SyncableProperties"`, `owner_kind=MoInflAffixTemplate`, dual sink to `_dropped` or `_exec_skips`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue595_affix_template_morphrules_sync_exec_skips.py -q
```

**Verdict: GO** — closes **#595**; refs **#138**, **#569**.