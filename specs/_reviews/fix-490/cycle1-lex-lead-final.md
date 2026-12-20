# Issue #490 — lex-lead cycle 1 (final)

## Bug selection (automation)

- Open **P0/P1 without PR:** none (#22 epic; **#318**/**#307** on open umbrella **#343**; **#305** ready-for-human).
- **Chosen:** **#490** (P2, **#138** never-silent slice) — `texts._apply_genres` genre apply/Add failures only reached `dropped` when a collector was wired.

## Diagnosis

`apply_texts` → `_apply_genres` reports genre linkage losses through a local `_drop` that called `dropped.append` unconditionally. Move runs with `context._exec_skips` and `dropped=None` therefore omitted those TEXTS genre losses from `RunReport.extra_skips` even though apply/Add had failed (same Preview-vs-Move sink as **#486**/**#488**).

## Resolution

- Add `categories._append_dropped_once_or_exec_skip` (dual sink; `GrammarCategory.TEXTS`).
- Route `_apply_genres` `_drop` through the helper; thread `ctx` from `apply_texts`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue490_text_genre_exec_skips.py tests/unit/test_issue161_text_genres.py -q
```

**Verdict: GO** — refs **#490**, **#138**.