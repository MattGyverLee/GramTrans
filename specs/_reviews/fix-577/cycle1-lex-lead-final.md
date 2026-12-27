# Issue #577 — phonemes exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22/#305 human-scale; only open labeled bugs **#319**/**#456** are ready-for-human / infra).
- **Filed and fixed:** **#577** (P2, **#138** never-silent) — `phonemes_execute_action` logged sync failures but did not route them to `context._exec_skips`, and swallowed `apply_carrier_b` failures when `context._dropped` was unwired. Sibling to **#575** ph_environment (**#576**).

## Diagnosis

After GUID-preserving create, `Phonemes.GetSyncableProperties` / `ApplySyncableProperties` failures only hit the logger; exec-skips-only harnesses saw hollow phonemes with no `Skip`. Carrier B used bare `except Exception: pass` (same defect class as **#575**).

## Resolution

- Add `_report_phoneme_drop` dual sink (`GrammarCategory.PHONEMES`).
- On sync failure, report `field_name="SyncableProperties"` (retain warning log).
- On `apply_carrier_b` raise, report `field_name="ImportResidue"`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue577_phonemes_exec_skips.py -q
```

**Verdict: GO** — closes **#577**; refs **#138**, **#16**, **#575**.