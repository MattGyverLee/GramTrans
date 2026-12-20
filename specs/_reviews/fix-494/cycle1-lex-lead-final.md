# Issue #494 — lex-lead cycle 1 (final)

## Bug selection (automation)

- Open **P0/P1 without PR:** none (#22 epic; #318/#307 on open **#343**).
- **Chosen:** **#494** (P2, **#138** never-silent slice) — `texts._rebind_or_drop` only reported Preview→Move LINK rebind failures via `append_dropped_once(dropped, …)`.

## Diagnosis

`_apply_genres` and `_apply_segment_tags` call `_rebind_or_drop` for every planned LINK. Call paths with `dropped=None` and `context._exec_skips` wired therefore omitted TEXTS reference rebind losses from `RunReport.extra_skips` (same sink as **#490**/**#492**).

## Resolution

- Route the rebind-failure `DroppedItemRecord` through `categories._append_dropped_once_or_exec_skip` (`GrammarCategory.TEXTS`).
- Thread `ctx` from `apply_texts` → `_apply_genres` / `_apply_segment_tags` → `_rebind_or_drop`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue494_text_rebind_exec_skips.py -q
```

**Verdict: GO** — refs **#494**, **#138**.