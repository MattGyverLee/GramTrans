# Issue #593 — closure inflection-class sync/Carrier B exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22 epic, #305 human-only).
- **Open P2 bugs without PR:** #456 (FlexToolsMCP infra), #319 (human-scale multiparagraph). Phonology/grammar Carrier B train **#577**–**#591** on open PRs **#578**–**#592**.
- **Filed and fixed:** **#593** (P3, **#138** never-silent) — `_sync_inflection_class_properties` swallowed infl-class sync and Carrier B when only `context._exec_skips` was wired (feature 028 closure create path).

## Diagnosis

After GUID-preserving `IMoInflClassFactory.Create`, `_sync_inflection_class_properties` used bare `except Exception: pass` on both the `GetSyncableProperties` / `ApplySyncableProperties` pair and `apply_carrier_b` — same defect class as **#591** on `_sync_pos_properties`. Exec-skips-only harnesses saw closure-created inflection classes as fully synced.

## Resolution

- Add `_report_closure_inflection_class_drop` dual sink (`GrammarCategory.INFLECTION_CLASSES`, owner kind `MoInflClass`).
- On sync failure, report `field_name="SyncableProperties"` (keep warning log).
- On `apply_carrier_b` raise, report `field_name="ImportResidue"`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue593_closure_infl_class_exec_skips.py -q
```

**Verdict: GO** — closes **#593**; refs **#138**, **#591**.