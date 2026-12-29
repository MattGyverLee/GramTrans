# Issue #889 — lex-lead cycle 1 (final)

## Bug selection (automation)

- Open **P0/P1 without PR:** none (#305/#22 ready-for-human; open bugs **#319** / **#456** ready-for-human).
- **Self-filed:** **#889** (P2, **#138** slice) — Feature 026 `apply_residue` wrapped in `texts._safe` swallows `apply_carrier_b` **#884** `WRITE_FAILED`.

## Diagnosis

Move tags `Text` / `StTxtPara` / `WfiWordform` / `WfiAnalysis` through `_safe(apply_residue)`. `_safe` catches all exceptions at debug only. When `Description` exists but `set_String` silently no-ops, **#884** raises `WRITE_FAILED`; the tag is lost with no drop/exec_skip (grammar paths call `apply_carrier_b` directly and surface the failure).

## Resolution

- Add `texts._apply_residue_or_report` — try `apply_residue`, on `RuntimeError` containing `WRITE_FAILED` emit `DroppedItemRecord` via `_append_dropped_once_or_exec_skip`.
- Replace the four `_safe(apply_residue …)` call sites in `texts.py` and `wordforms.py`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue889_texts_residue_exec_skips.py -q
```

**Verdict: GO** — refs **#889**, **#138**, **#884**.
