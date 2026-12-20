# fix-502 text genre plan exec_skips — lex-lead cycle 1 (final)

## Issue selection

**#502** — P2 slice of **#138** on the stacked texts exec_skips chain (#492→#500). Plan-time `_decide_genres` still used `dropped.append` / `references.append_dropped_once` only; Move paths with `context._exec_skips` and no drop collector lost genre read/decide failures.

## Diagnosis

Preview `plan_texts` calls `_decide_genres` for each selected text. Issue #161 wired genre losses into `DroppedItemRecord`, but only when a `dropped` list is present. Sister fixes (#490/#496 apply-time, #500 WS capture plan-time) already route through `_append_dropped_once_or_exec_skip`; this was the remaining plan-time genre gap on the stack.

## Resolution

- Thread optional `ctx` into `_decide_genres` (from `plan_texts`).
- Genre read failures and per-genre `decide_reference` exceptions report via `_append_dropped_once_or_exec_skip` with `GrammarCategory.TEXTS`.
- Unit tests pin exec_skips and dropped-collector parity (mirror #496/#500 tests).

## Verdict

**GO** — report-only wiring; no write-path semantic change when genres succeed. Stacked on `fix-500-text-ws-capture-exec-skips` / open PR #501 chain.