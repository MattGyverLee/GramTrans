# Issue #466 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bug lacked an in-flight PR (**#318** / **#307** → open **#343**; **#22** epic; **#305** human-only). Filed and fixed new **P2** **#466** — Preview `decide_reference` / `_decide_reference_fields` drops discarded when `dropped` is unwired but `context._exec_skips` is (sibling to open **#460** throwaway `dropped=[]` for the same planner).

## Diagnosis

`_plan_entry_reference_decisions` used a closure-local `dropped=[]` when `context._dropped` was unset, so `decide_reference` → `append_dropped_once` never reached `RunReport.extra_skips` in host-free harnesses. Passing `dropped=None` once **#460** stops allocating `[]` makes `append_dropped_once` a no-op unless `context` is threaded through.

## Resolution

- Add `categories._append_dropped_once_or_exec_skip`.
- Extend `references.append_dropped_once` and `decide_reference` with optional `context`; route nil-collector drops to `_exec_skips`.
- Thread `context` through `_decide_reference_fields`, `_plan_entry_reference_decisions`, `_plan_entryref_type_decisions`, and `owned._plan_full_sense_reference_decisions`.
- Keep `dropped=None` when `_exec_skips` is wired; use `_append_dropped_once_or_exec_skip` for plan-time MoAffixProcess / unreproducible-allomorph drops in the same planner.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue466_decide_ref_exec_skips.py -q
```

**Verdict: GO** — refs **#466**, **#138**, **#460**, **#024**.