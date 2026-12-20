# Issue #488 — lex-lead cycle 1 (final)

## Diagnosis

Open P0/P1 without an open PR: none (#22 is feature-scale; **#318**/**#307** on open **#343**; **#305** ready-for-human). Selected **#488** (P2 **#138** never-silent slice; sibling to open **#486** paragraph/segment Create sink).

`apply_texts` → `_resolve_or_create_text_ex` reported text `TextOperations.Create` failures only through `dropped.append` when `dropped is not None`. A caller wiring `context._exec_skips` with `dropped=None` lost those create failures from `RunReport.extra_skips` even though Move surfaced a generic DEPENDENCY_UNRESOLVED skip for the unresolved text.

## Resolution

- Add `categories._append_dropped_once_or_exec_skip` (dual sink; same contract as **#484**/**#486**).
- Route the `_resolve_or_create_text_ex` create-failure `DroppedItemRecord` through the helper with `GrammarCategory.TEXTS`, threading `ctx` from `apply_texts`.

## Verification

- `tests/unit/test_issue488_text_create_exec_skips.py`
- `PYTHONPATH=src python3 -m pytest tests/unit/test_issue488_text_create_exec_skips.py -q`

**Verdict: GO** — refs #488 (**#138** text Create never-silent).