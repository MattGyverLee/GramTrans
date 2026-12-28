# Issue #845 — affix-template slot Add read-back — lex-lead cycle 1 (final)

**Verdict: GO**

## Issue selection

No open **P0/P1** bug without an open PR (#22, #305 human-only; #319/#456 ready-for-human; #837/#839/#841/#843 have open PRs). Filed and fixing **#845** — `_try_add_affix_template_slot_member` counted success without post-`Add` slot-sequence read-back (#386 only routed *raising* Add failures).

## Diagnosis

The helper returned normally after `tgt_seq.Add(tgt_slot)` when Add did not raise, so LCM/pythonnet silent no-ops left affix-template slot ref sequences empty or partial with no `DroppedItemRecord` or `exec_skips` entry.

## Resolution

- Read back membership via `_collection_already_has` on the slot sequence after Add; return only when the slot GUID is present.
- On failure, existing `dropped` / `context._exec_skips` paths with `WRITE_FAILED` detail (parity with #843).

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue845_affix_template_slot_readback.py \
  tests/unit/test_issue132_affix_template_slot_add.py \
  tests/unit/test_issue386_affix_template_slot_drop_sink.py -q
```