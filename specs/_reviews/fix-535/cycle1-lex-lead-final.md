# Issue #535 — lex-lead cycle 1 (final)

## Issue selection

No open P0/P1 bug lacks an open PR (#22 epic, #305 human-only; #318/#307 on open #343). Selected **#535** (P3 / **#138** exec_skips umbrella): Move apply paths on the plan-time reversal stack (**#534**) still reported only to a per-call `dropped` list.

## Diagnosis

On `fix-533` tip, `_report_reversal_drop` dual-sinks plan-time losses (#529–#533) but Move helpers still used bare `dropped.append` or gated on `dropped is not None`:

- `_ensure_target_index`, `_create_top_level_entry`, `_create_sub_entry`, `apply_reversals`
- `_set_reversal_form_alt` for non-primary `ReversalForm` alts (#46)
- `_report_formless_entry` had regressed to `dropped.append` off the #521 stack

Harnesses wiring `context._exec_skips` without `dropped` therefore saw silent losses while Preview still planned the entry. Parallel fix **#523** / PR **#524** on the `fix-521` branch does not include plan-time stack commits.

## Resolution

- Reintroduce `_formless_drop_record` and route all listed paths through `_report_reversal_drop(dropped, ctx, record)`.
- Thread `ctx` into `_ensure_target_index`, `_set_reversal_form_alt`, and their call sites in `_apply_one_entry`.

## Verification

- `tests/unit/test_issue535_reversal_apply_exec_skips.py` (five host-free cases)
- `tests/unit/test_issue533_reversal_plan_pos_exec_skips.py`
- `tests/unit/test_ws_path_fidelity.py::test_set_reversal_form_alt_reports_a_handle_miss`

**Verdict: GO** — report-only wiring; no semantic change when both collectors are present.