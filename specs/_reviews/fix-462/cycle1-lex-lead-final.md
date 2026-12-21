# Issue #462 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bug lacked an in-flight PR (**#318** / **#307** → **#343**; **#22** epic; **#305** human-only). Filed and fixed new **P2** **#462** — Preview `#127` entryref update plan throwaway `dropped=[]` vs value-merge `DroppedItemRecord`s (sibling to open **#460** entry-reference plan sink).

## Diagnosis

`categories._plan_entryref_update_decisions` allocated `dropped = []` whenever `context._dropped` was unset. `_merge_entryref_value_fields` reported HideMinorEntry / Summary failures only through that list, so host-free harnesses wiring solely `context._exec_skips` lost those rows from `RunReport.extra_skips`.

## Resolution

- Add `_append_dropped_once_or_exec_skip` (drop list when wired, else `Skip` on `context._exec_skips`).
- Thread optional `context` into `_merge_entryref_value_fields` and route `_drop` through the helper.
- In `_plan_entryref_update_decisions`, keep `dropped=None` when `_exec_skips` is wired (no throwaway list).

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue462_entryref_update_exec_skips.py -q
```

**Verdict: GO** — refs **#462**, **#138**, **#127**, **#460**.