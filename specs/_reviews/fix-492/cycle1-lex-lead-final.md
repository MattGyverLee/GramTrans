# Issue #492 — lex-lead cycle 1 (final)

## Bug selection (automation)

- Open **P0/P1 without PR:** none (#22 epic; **#318**/**#307** on open umbrella **#343**; **#305** ready-for-human).
- **Chosen:** **#492** (P2, **#138** never-silent slice) — `texts._create_text_tag` and `_apply_segment_notes` only reached `dropped` when a collector was wired; **#490** on open **#491**.

## Diagnosis

`apply_texts` → `_apply_paragraphs` → `_apply_segment_tags` → `_create_text_tag` reports text-markup tag creation failures with `dropped.append` only. `_apply_segment_notes` does the same for deferred note reproduction (T039). Move runs with `context._exec_skips` and `dropped=None` therefore omitted those TEXTS segment losses from `RunReport.extra_skips` (same Preview-vs-Move sink as **#486**/**#490**).

## Resolution

- Add `categories._append_dropped_once_or_exec_skip` (dual sink; `GrammarCategory.TEXTS`).
- Route `_create_text_tag` and `_apply_segment_notes` through the helper; thread `ctx` from `_apply_paragraphs` through `_apply_segment_tags`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue492_text_tag_exec_skips.py -q
```

**Verdict: GO** — refs **#492**, **#138**.