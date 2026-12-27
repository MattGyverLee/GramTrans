# Issue #691 — strata shell create exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22/#305 human-scale; train through **#689** on open **#690**).
- **Filed and fixed:** **#691** (P2, **#138** never-silent) — `strata_execute_action` `_create_with_guid` `RuntimeError` re-raised without category `Skip` when only `context._exec_skips` is wired. Sibling shell-create slices: **#689** (ph_environment, open **#690**); sync/Carrier B for strata tracked on **#579** (open **#580**).

## Diagnosis

`strata_execute_action` called `_create_with_guid` outside any sink-aware guard. `transfer.execute` recorded `LeafExecutionFailure` without `GrammarCategory.STRATA` in the run report — same defect class as **#689**.

## Resolution

- Wrap shell create in `try`/`except RuntimeError`.
- On failure: `DroppedItemRecord` / `Skip(DEPENDENCY_UNRESOLVED)` when wired; `ActionOutcome.skipped(..., recorded=True)`; skip sync, Carrier B, and deferred phon-rule stratum tail.
- Fail loud when neither sink is wired.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue691_strata_create_exec_skips.py -q
```

**Verdict: GO** — closes **#691**; refs **#138**, **#579** / **#580**, **#689**.