# Issue #539 — reversal plan decide_reference REPORT_DROPPED exec_skips — lex-lead cycle 1 (final)

**Verdict: GO**

## Issue selection

No open **P0/P1** bugs lack a dedicated open fix PR (#318/#307 on umbrella **#343**; #22 epic). Filed and fixed new **P2** **#539** — **#533** only wired the explicit `PartsOfSpeechOA is None` guard; `decide_reference` REPORT_DROPPED (e.g. shared-default diverged) still no-oped on `dropped=None` exec_skips-only hosts.

## Diagnosis

On `fix-537-reversal-form-import-exec-skips`, `_decide_reversal_category` calls `references.decide_reference(..., dropped=dropped)`. The resolver's `_report` helper uses `append_dropped_once`, which no-ops when `dropped` is `None`. Harnesses that wire only `ctx._exec_skips` therefore miss plan-time reversal-category divergence reports even though the `ReferenceDecision` carries `dropped`.

## Resolution

- After `decide_reference`, when the action is REPORT_DROPPED, `decision.dropped` is set, and the per-call `dropped` list is `None`, route through `_report_reversal_drop` (issue **#539**).
- Host-free tests in `tests/unit/test_issue539_reversal_plan_pos_decide_ref_exec_skips.py` (exec_skips-only + dropped-collector paths).

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue539_reversal_plan_pos_decide_ref_exec_skips.py -q
```

NOT live-verified (host-free unit tests only).

Closes #539. Stacked on **#537** / PR **#538**.