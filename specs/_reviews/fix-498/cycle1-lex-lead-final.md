# Issue #498 — lex-lead cycle 1 (final)

## Bug selection (automation)

- Open **P0/P1 without PR:** none (#22 epic; **#318**/**#307** on open **#343**; **#305** ready-for-human).
- **Chosen:** **#498** (P2, **#138** never-silent slice) — `texts._apply_segment_tags` `continue` when `apply_reference` and `target_item` are both `None`; **#496** on open **#497**.

## Diagnosis

After **#494** rebind wiring, Move still called `apply_reference` inside `_safe`. A `None` return with no `decision.target_item` fell through with bare `continue`, so TEXTS segment tag losses never reached `context._exec_skips` when `dropped=None` (same Preview-vs-Move sink as **#492**).

## Resolution

- Emit one `DroppedItemRecord` through `categories._append_dropped_once_or_exec_skip` (`GrammarCategory.TEXTS`) before `continue`.
- `ctx` already threaded on the **#492** stack.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue498_text_tag_apply_exec_skips.py -q
```

**Verdict: GO** — refs **#498**, **#138**.