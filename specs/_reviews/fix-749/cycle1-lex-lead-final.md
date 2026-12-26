# Issue #749 — references append_dropped_once throwaway exec_skips — lex-lead cycle 1 (final)

**Verdict: GO**

## Issue selection

No open **P0/P1** bugs lack an unfixed open PR on `main` (**#735**–**#747** train on open **#736**–**#748**). Filed and fixed new **P2** **#749** — **#138** visibility gap for `decide_reference` / `apply_reference` REPORT_DROPPED when harnesses pass throwaway `dropped=[]` and only `context._exec_skips`.

## Diagnosis

`references.append_dropped_once` checked the closure-local `dropped` argument before `context._exec_skips`. Throwaway `dropped=[]` is not `None`, so #466-covered `dropped=None` tests passed while Move/closure walks discarded reference drops (**#285** writer seam).

## Resolution

- Route through canonical precedence: `context._dropped` → `context._exec_skips` (via `categories._append_dropped_once_or_exec_skip`) → local `dropped`.
- Add `tests/unit/test_issue749_reference_throwaway_exec_skips.py` for `dropped=[]` + `ctx._exec_skips` posture.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue749_reference_throwaway_exec_skips.py tests/unit/test_issue466_decide_ref_exec_skips.py -q
```

NOT live-verified (host-free unit tests only).

Closes #749. Follow-up to **#466** / **#285**.