# Issue #436 — ReversalForm exec_skips sink — lex-lead cycle 1 (final)

**Verdict: GO**

## Issue selection

No open **P0/P1** bugs lack an unfixed open PR on `main` (#22 epic; #305 human-only; #318/#307 on open **#343**; #378–#434 on open fix PRs). Filed and fixed new **P2** **#436** — **#138** visibility gap for `ReversalForm` write failures when only `context._exec_skips` is wired.

## Diagnosis

`reversals._set_reversal_form_alt` reported failures only on the per-run `dropped` list (#46 / #372). Callers that wire `context._exec_skips` but omit `dropped` and `context._dropped` lost alt write failures on `RunReport.extra_skips`, matching the Preview-vs-Move gap **#380** closed for morph-bundle refs. `_create_sub_entry` also omitted `dropped`/`ctx` on the primary alt write (#365 partial overlap).

## Resolution

- Add `_report_reversal_form_write_failure`: prefer `context._dropped`, then `context._exec_skips` (`Skip(DEPENDENCY_UNRESOLVED)`, `GrammarCategory.ENTRY`), then explicit `dropped`.
- Thread optional `ctx` through `_set_reversal_form_alt` / `_create_sub_entry` / `_apply_one_entry`.
- ImportError on the .NET path reports through the same helper (same reason shape as #372).

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue436_reversal_form_exec_skips.py -q
```

NOT live-verified (host-free unit tests only).

Closes #436. Complements open **#364**/**#373**/**#366** (drop-collector-only slices).