# Issue #460 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bug lacked an in-flight PR (**#318** / **#307** → **#343**; **#22** epic; **#305** human-only). Selected filed **P2** **#460** (Preview entry-reference plan throwaway `dropped=[]` vs **#452** cyclic guard).

## Diagnosis

`categories._plan_entry_reference_decisions` always assigned `dropped = []` when `context._dropped` was unset. Harnesses that wire only `context._exec_skips` therefore passed a throwaway list into `owned.plan_owned_object_decisions`, so the cyclic owned-object guard’s `DroppedItemRecord` never reached `RunReport.extra_skips` even though Move-style hosts expect FR-019 continuity through `_exec_skips`.

## Resolution

- Add `_report_owned_plan_drop` / `_skip_category_for_owned_plan` (precedence: `context._dropped` → `context._exec_skips` → local `dropped`, matching **#452** / **#454**).
- Route `plan_owned_object_decisions` cyclic guard through `_report_owned_plan_drop`.
- In `_plan_entry_reference_decisions`, keep `dropped=None` when `_exec_skips` is wired (do not allocate `[]`).

## Verification

- `tests/unit/test_issue460_plan_entry_exec_skips.py`

**Verdict: GO** — refs **#460**, **#138**, **#452**.