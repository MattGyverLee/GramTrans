# Issue #855 — TagsOC Add read-back — lex-lead cycle 1 (final)

**Verdict: GO**

## Issue selection

No open **P0/P1** bug without an open PR; **#319** / **#456** are `ready-for-human`; **#837**–**#853** have open PRs. Self-filed **#855** — `_raw_create_text_tag` treated any non-raising `TagsOC.Add` as success (#492 only covered total create failure).

## Diagnosis

Per-segment text-markup tags use the raw LCM `IStText.TagsOC` + `ITextTagFactory` path. A silent Add no-op left the tag off the text with no `DroppedItemRecord` / `exec_skips` line.

## Resolution

- `_iter_tags_oc_members` / `_tags_oc_has_member` for membership read-back.
- `_raw_create_text_tag`: idempotent return when already present; post-Add read-back; `WRITE_FAILED` surfaced via `_failure_out` and `_create_text_tag` drop/`exec_skips` sink.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue855_text_tag_tagsoc_readback.py \
  tests/unit/test_issue492_text_tag_exec_skips.py -q
```

Fixes #855; refs #132 / #026.