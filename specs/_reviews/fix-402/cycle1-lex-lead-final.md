# Issue #402 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bugs lack a dedicated open PR with unfixed code on `main` (#22 epic; #305 human-only; **#318**/**#307** reconciled on open **#343** sign-off; exec_skips batches on open **#379**–**#401**). Filed and fixed new **P2** **#402** — **#138** dropped-record sink for entry-closure MSA (`_report_dropped_msa`) reporting.

## Diagnosis

`_report_dropped_msa` (FR-010) appended `DroppedItemRecord` rows only when the per-run `dropped` collector was wired. Callers that wire `context._exec_skips` but omit `context._dropped` lost morphosyntax analysis failures on the Move report — the same visibility gap **#400** closed for created-POS owned-collection fill.

## Resolution

- Add `_msa_skip_report_kw(context)` and optional `exec_skips` / `category` on `_report_dropped_msa`.
- When `dropped` is wired: unchanged drop records.
- Otherwise append one `Skip(DEPENDENCY_UNRESOLVED)` on `exec_skips` (closure category when known).
- Thread `context` into `_create_via_wrapper_or_reuse` and all closure call sites.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue402_msa_exec_skips.py -q
```

**Verdict: GO** — closes #402 (host-free unit tests only; not live-verified).