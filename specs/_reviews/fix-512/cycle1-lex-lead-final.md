# Issue #512 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bug lacks an open PR with unfixed code on `main` (#318/#307 on **#343**; text chain **#510** on **#511**). Filed and selected **P2** **#512**: remaining plan-time never-silent gap in `texts.plan_texts` / `Texts.GetAll`.

## Diagnosis

On the stacked text exec_skips chain (#492→#510), `plan_texts` still returned `[]` on `Texts.GetAll` exceptions (and when the source exposes no `Texts` ops) with no `_append_dropped_once_or_exec_skip`. Preview therefore planned zero texts with no `RunReport.extra_skips` line when the harness wires `ctx._exec_skips` only.

## Resolution review

- Report once when `TextOperations` is missing or `GetAll` raises; legitimate empty inventory unchanged.
- `tests/unit/test_issue512_text_getall_plan_exec_skips.py` covers exec_skips-only and dropped-collector paths.

## Verdict

**GO** — host-free unit tests sufficient; stacked on `fix-510-text-tags-read-plan-exec-skips` / open PR #511 chain.