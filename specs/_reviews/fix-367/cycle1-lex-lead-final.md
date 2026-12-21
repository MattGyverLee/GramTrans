# Issue #367 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bugs lack a dedicated open PR on unfixed `main` (**#22** epic; **#305** human-only; **#318**/**#307** on open **#343**; reversal gaps **#359**–**#365** on open **#360**–**#366**). Filed and fixed new **P2** **#367** (never-silent gap when a reversal entry has no `SensesRS` collection).

## Diagnosis

`reversals._link_remaining_senses` gained drop reporting for failed `.Add()` in **#361**, but `coll is None` still returned without recording anything. When Move targets a malformed or partial entry proxy, planned sense links vanish from the run report. `owned._link_resolved_item` already treats a missing collection as a reported write failure (**#316**).

## Resolution

- When `dropped` is wired and `senses` is non-empty, emit one `DroppedItemRecord` per sense with reason `SensesRS unavailable on entry`.
- Stack on **#361** branch (open **#362**) so call sites already pass `dropped`.
- Host-free tests: `tests/unit/test_issue367_reversal_senses_missing_coll.py`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue361_reversal_senses_link.py \
  tests/unit/test_issue367_reversal_senses_missing_coll.py -q
```

**NOT live-verified** (host-free fakes only).

## Verdict

**GO** — fix #367; refs #361 / open #362 (shared call-site wiring).