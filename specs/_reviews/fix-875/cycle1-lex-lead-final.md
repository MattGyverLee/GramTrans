# Issue #875 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

No open P0/P1 bugs without PRs; labeled P2 bugs #319/#456 are `ready-for-human`. Self-filed slice **#875** — `texts._raw_create_paragraph` `ParagraphsOS.Add` silent no-op (#855 `#TagsOC` sibling, umbrella #132).

## Diagnosis

The flexicon#242 / blank-content raw paragraph path owns via `ParagraphsOS.Add` then sets `Contents`. Only factory/exceptions were visible; a non-raising `Add` that left the paragraph off the collection still returned the paragraph handle, so `_apply_paragraphs` incremented `_created_paras` and attached segments to a non-owned paragraph.

## Resolution

- `_iter_paragraphs_os_members` / `_paragraphs_os_has_member` (identity + GUID read-back, #855 shape).
- `_raw_create_paragraph`: pre-check idempotence, `Add`, post-`Add` read-back before `Contents`; `WRITE_FAILED` via optional `_failure_out`.
- `_create_paragraph` / `_apply_paragraphs`: route read-back failures to `DroppedItemRecord` / `exec_skips` with `field_name=ParagraphsOS` (#492 parity).

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue875_paragraphs_os_readback.py \
  tests/unit/test_texts_fullcopy_defects.py -q
```

**Verdict: GO**