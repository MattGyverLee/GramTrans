# Issue #138 — lex-lead cycle 1 (partial repair write tally)

## Issue selection (lex-lead)

- **Open P0/P1 without a dedicated open PR:** none on unfixed `main` (#22 epic; #305 ready-for-human; #318/#307/#331 fixes await merge in open PRs #343/#336).
- **Chosen:** **#138** (P3 umbrella, no open PR for this slice) — cycle-3 QC follow-up: a partial `FeaturesRS` repair must increment `_struct_type_features_rs_writes` when the target mutated, even if reporting the Skip fails.

## Diagnosis

The repair-path `except` appended the `Skip` before incrementing `writes`. If `Skip(...)` raised (run-report wiring, harness double-count guard, or any future validation), control fell through to the per-type outer `except` with `inserted` non-empty but `writes` still zero. The live gate and Preview “Repair row count == Move writes” invariant then under-counted a real mutation.

## Resolution

- Track `wrote_features_rs` per struct-type iteration.
- On partial repair, increment `writes` (and set the flag) **before** appending the repair-failure `Skip`.
- On the outer per-type `except`, increment `writes` when `inserted` is non-empty and the flag is still false (covers any remaining report-path failure after a partial insert).

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue108_features_rs_repair.py -q
```

**NOT live-verified** (host-free fakes only).

**Verdict: GO** — refs #138 (partial-repair write tally robustness).