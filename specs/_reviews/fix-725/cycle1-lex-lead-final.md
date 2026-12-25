# Issue #725 — owned throwaway `dropped=[]` exec_skips sink — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bug without an open PR (#22 epic; #305 human-only; **#711**–**#723** on open **#712**–**#724**). Filed and fixed **P2** **#725** — **#138** visibility gap when entry closure passes throwaway `dropped=[]` while only `context._exec_skips` is wired; closed **#448** tests used `dropped=None`, so precedence bug survived on the Move path.

## Diagnosis

`owned._report_owned_child_ref_drop` and `_report_owned_drop` appended to the local `dropped` argument before consulting `context._dropped` or `context._exec_skips`. `_walk_lex_entry_closure` always substitutes `dropped=[]` when `context._dropped` is unset, so exec-skips-only harnesses lost owned-child ref/create/sync failures. The `_apply_child_refs` categories `ImportError` handler called `_append_dropped(dropped, …)` directly with the same effect.

## Resolution

- Reorder sinks to match `_report_entry_closure_create_failure`: `context._dropped` → `context._exec_skips` → local `dropped`.
- Route the categories `ImportError` path through `_report_owned_child_ref_drop` with `ctx`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue725_owned_throwaway_drop_exec_skips.py \
  tests/unit/test_issue448_apply_child_refs_exec_skips.py \
  tests/unit/test_issue446_owned_child_exec_skips.py \
  tests/unit/test_issue344_child_refs_import.py -q
```

**Verdict: GO** — closes #725.