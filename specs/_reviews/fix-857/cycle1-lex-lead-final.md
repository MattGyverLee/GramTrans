# Issue #857 — text GenresRC Add read-back — lex-lead cycle 1 (final)

**Verdict: GO**

## Issue selection

No open **P0/P1** bug without an open PR; **#319** / **#456** are `ready-for-human`; **#837**–**#855** have open PRs. Self-filed **#857** — `texts._apply_genres` inlined `GenresRC.Add` and skipped the shared reference-collection read-back (#839 fixes the helper only).

## Diagnosis

After `apply_reference` resolved a genre, `_apply_genres` treated a non-raising `coll.Add` as success. The path never called `_add_resolved_to_reference_collection`, so silent LCM/pythonnet no-ops could leave genres off the text with no TEXTS `exec_skips` / drop row (#490/#496 already wired the sink).

## Resolution

- Post-`Add` membership via `categories._collection_already_has` on the text's `GenresRC`.
- `WRITE_FAILED` through existing `_drop` → `_append_dropped_once_or_exec_skip` (`GrammarCategory.TEXTS`).
- Partial-apply parity when Add raises but read-back confirms (#111).

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue857_text_genre_genresrc_readback.py \
  tests/unit/test_issue490_text_genre_exec_skips.py \
  tests/unit/test_issue161_text_genres.py -q
```

Fixes #857; refs #132 / #161.