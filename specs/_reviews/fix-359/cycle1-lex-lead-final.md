# Issue #359 — lex-lead cycle 1 (final)

## Issue selection

Open P0/P1 bugs without an open PR: none (#318/#307 on **#343**; #305/#22 human-only; #346 on **#358**). Selected new **P2** **#359** — never-silent gap on `reversals._apply_pos_decision`.

## Diagnosis

`categories._call_apply_reference` (#325) and `owned._apply_child_refs` record `apply_reference failed: {ExcType}: {msg}` for `AttributeError`/`TypeError`. `_apply_pos_decision` caught those exceptions with bare `pass`, so a reversal entry could finish Move with `PartOfSpeechRA` unwired and no `DroppedItemRecord`.

## Resolution

- Mirror #325: append one `DroppedItemRecord` on `(AttributeError, TypeError)` with reason `apply_reference failed: {type}: {msg}`.
- `RuntimeError` and `UnmappedItemClassError` handling unchanged.

## Verification

- `tests/unit/test_issue359_reversal_pos_apply.py`

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue359_reversal_pos_apply.py -q
```

**Verdict: GO** — refs #359.