# Issue #591 — closure POS sync/Carrier B exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22 epic, #305 human-only).
- **Open P2 bugs without PR:** #456 (FlexToolsMCP infra), #319 (human-scale multiparagraph). Phonology/grammar Carrier B train **#577**–**#589** on open PRs **#578**–**#590**.
- **Filed and fixed:** **#591** (P3, **#138** never-silent) — `_sync_pos_properties` swallowed POS sync and Carrier B when only `context._exec_skips` was wired (feature 028 closure create path).

## Diagnosis

After GUID-preserving `IPartOfSpeechFactory.Create`, `_sync_pos_properties` used bare `except Exception: pass` on both the `GetSyncableProperties` / `ApplySyncableProperties` pair and `apply_carrier_b` — same defect class as **#571** / **#589** on leaf execute paths. Exec-skips-only harnesses saw closure-created POS objects as fully synced.

## Resolution

- Add `_report_closure_pos_drop` dual sink (`GrammarCategory.GRAM_CATEGORIES`, owner kind `PartOfSpeech`).
- On sync failure, report `field_name="SyncableProperties"` (keep warning log).
- On `apply_carrier_b` raise, report `field_name="ImportResidue"`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue591_closure_pos_exec_skips.py -q
```

**Verdict: GO** — closes **#591**; refs **#138**, **#172**, **#571**.