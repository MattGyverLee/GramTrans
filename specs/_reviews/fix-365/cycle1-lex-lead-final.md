# Issue #365 — lex-lead cycle 1 (final)

## Issue selection

Open **P0/P1** bugs without an in-flight PR: none (#318 P1 on **#343**; #305/#22 human-only; #363/#361/#359 have open reversal PRs **#364**/**#362**/**#360**).

Selected new **P2** **#365** — never-silent gap on `reversals._create_sub_entry`.

## Diagnosis

`_apply_one_entry` threads `dropped` into every non-primary `_set_reversal_form_alt` call. `_create_sub_entry` writes the **primary** alt immediately after factory create but called `_set_reversal_form_alt(...)` without `dropped` or `entry_guid`, so write failures on sub-entries vanished from Move reports (Principle I).

## Resolution

- Pass `dropped` and `decision.source_entry_guid` through to `_set_reversal_form_alt` on the sub-entry primary alt path.
- No change to top-level `ReversalEntries.Create` (form supplied at create).

## Verification

- `tests/unit/test_issue365_sub_entry_form_drop.py`

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue365_sub_entry_form_drop.py -q
```

**Verdict: GO** — closes #365.