# Issue #500 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bugs lack a dedicated open PR with unfixed code on `main` (**#22** epic; **#318**/**#307** on open **#343**; **#305** ready-for-human). **#498** already has in-flight **#499**. Filed and fixed new **P2** **#500** — **#138** never-silent slice for Preview `plan_texts` FR-020 WS capture.

## Diagnosis

`texts.capture_per_ws`, `capture_vernacular`, and `_capture_notes` (called from `_walk_paragraphs` during `plan_texts`) appended `DroppedItemRecord` rows only via `dropped.append`. Host-free harnesses that wire `context._exec_skips` without a per-run `dropped` list lost unmappable WS slot losses from `RunReport.extra_skips` even though segment/paragraph plans were still built from partial captures.

## Resolution

- Add `_report_ws_not_mapped` routing through `categories._append_dropped_once_or_exec_skip` (`GrammarCategory.TEXTS`).
- Optional `ctx` on the three capture helpers; thread `ctx` from `_walk_paragraphs`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue500_text_ws_capture_exec_skips.py -q
```

## Verdict

**GO** — bounded #138 slice; no classifier or Move apply semantics change.