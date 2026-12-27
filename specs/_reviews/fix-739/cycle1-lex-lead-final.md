# Issue #739 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bugs lack a dedicated open PR (#22/#305 human-only; **#735**/**#737** on open **#736**/**#738**). Filed and fixed new **P2** **#739** — **#138** MSA drop sink precedence when `_walk_lex_entry_closure` uses throwaway `dropped=[]`.

## Diagnosis

Closed **#402** wired `_report_dropped_msa` to `exec_skips` when `dropped is None`. `_walk_lex_entry_closure` substitutes throwaway `dropped=[]` when only `context._exec_skips` is wired, so the `if dropped is not None` guard hid MSA losses from `RunReport.extra_skips` on Move harness paths.

## Resolution

- Thread `context` through `_msa_skip_report_kw` into `_report_dropped_msa`.
- Sink precedence: `context._dropped` → `context._exec_skips` / `exec_skips` kwarg → local `dropped`.
- Unit tests: new throwaway-list case; existing **#402** tests unchanged.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue739_msa_throwaway_exec_skips.py \
  tests/unit/test_issue402_msa_exec_skips.py -q
```

**Verdict: GO** — closes #739 (host-free unit tests only; not live-verified).