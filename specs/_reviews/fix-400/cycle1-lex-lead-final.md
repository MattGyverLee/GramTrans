# Issue #400 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bugs lack a dedicated open PR with unfixed code on `main` (#22 epic; #305 human-only; **#318**/**#307** reconciled on `main` but issues still open pending **#343** sign-off; never-silent exec_skips batches on open **#379**–**#399**). Filed and fixed new **P2** **#400** — **#138** dropped-record sink for created-POS owned-collection fill reporting.

## Diagnosis

`_record_unfilled_pos_collections` (issue **#107**) logged and appended one `DroppedItemRecord` per `POS_OWNED_COLLECTION_FIELDS` entry only when `dropped` was wired. Callers that wire `exec_ctx._exec_skips` but omit the per-run drop collector lost the loss on the Move report — the same visibility gap **#388** closed for UPDATE scalar/enrichment failures.

## Resolution

- Add optional `exec_skips=` to `_record_unfilled_pos_collections` and thread it from `execute()` / `_fill_created_pos_collections`.
- When `dropped` is wired: unchanged drop records.
- Otherwise append one `Skip(DEPENDENCY_UNRESOLVED)` per unfilled collection field (`action.category`, POS source GUID).

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue400_unfilled_pos_exec_skips.py -q
```

**Verdict: GO** — closes #400 (host-free unit tests only; not live-verified).