# Issue #496 — lex-lead cycle 1 (final)

## Diagnosis

Open P0/P1 without PR: none (#318 on **#343**; #22 epic). Picked **#496** (P2 **#138** slice): sibling gap left after **#490** genre `_drop` wiring — `texts._apply_genres` still forwarded `UnmappedItemClassError.dropped` through `references.append_dropped_once`, which no-ops when `dropped=None` while Move wires `context._exec_skips`.

## Resolution

Route the `UnmappedItemClassError` handler through `categories._append_dropped_once_or_exec_skip` with `GrammarCategory.TEXTS`; `ctx` was already threaded from `apply_texts` on the **#494** stack.

## Verification

`tests/unit/test_issue496_text_genre_unmapped_exec_skips.py` — exec_skips-only and wired-`dropped` regression.

**Verdict: GO**