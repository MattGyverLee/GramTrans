# Issue #486 — lex-lead cycle 1 (final)

## Bug selection (automation)

- Open **P0/P1 without PR:** none (#22 epic; #318/#307 on open umbrella **#343**).
- **Chosen:** **#486** (P2, **#138** never-silent slice) — `texts._apply_paragraphs` paragraph `Create` and `AppendSentence` structural failures only reached `dropped` when a collector was wired.

## Diagnosis

Move calls `_apply_paragraphs` with `context._exec_skips` on full `execute()` runs while unit harnesses and some call paths pass `dropped=None`. Paragraph create exceptions, unmappable-baseline `None` returns, and `AppendSentence` failures appended `DroppedItemRecord` only to `dropped`, so those TEXTS structural losses never appeared in `RunReport.extra_skips`.

## Resolution

- Add `categories._append_dropped_once_or_exec_skip` (dual sink: `_dropped` collector or `context._exec_skips`, `GrammarCategory.TEXTS`).
- Route the three `_apply_paragraphs` loss sites through the helper with `ctx`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue486_texts_paragraph_exec_skips.py -q
```

**Verdict: GO** — refs **#486**, **#138**.