# Issue #569 — adhoc MorphRules sync — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22/#305 human-scale; slice queue #504–#556 already on `main` with open issues awaiting `Fixes #N` close).
- **Filed and fixed:** **#569** (P2, **#138** never-silent) — `adhoc_compound_rules_execute_action` swallowed `MorphRules.GetSyncableProperties` / `ApplySyncableProperties` failures when `context._dropped` was unwired but `context._exec_skips` was wired. Entry/sense/allomorph closure reports via **#376**/**#374**; this rules write path did not.

## Diagnosis

After create-with-GUID, a bare `except (AttributeError, TypeError): pass` around flexicon morph-rule sync left hollow rules (no Name/Description/Disabled) with no `DroppedItemRecord` and no `Skip` on exec_skips-only harnesses.

## Resolution

- Hoist `dropped = getattr(context, "_dropped", None)` before sync.
- On sync failure, `_report_adhoc_drop` with `field_name="SyncableProperties"` and `owner_kind=class_name`, `ctx=context`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue569_adhoc_morphrules_sync_exec_skips.py \
  tests/unit/test_issue554_adhoc_first_allo_guid_exec_skips.py -q
```

**Verdict: GO** — closes **#569**; refs **#138**, **#376**.