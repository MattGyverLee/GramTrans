# Issue #837 — create-time adhoc RestOf*RS read-back — lex-lead cycle 1 (final)

**Verdict: GO**

## Issue selection

No open **P0/P1** bug without an open PR (#22, #305 human-only; #319/#456 ready-for-human). Filed and fixing **#837** — `_try_add_adhoc_rest_rs_member` create-time tail wiring counted success without post-`Add` collection read-back (#825 fixed the same silent no-op only on the #134 late repair pass).

## Diagnosis

The shared helper returned `True` after `coll.Add(member)` when Add did not raise, so LCM/pythonnet silent no-ops on `RestOfAllosRS` / `RestOfMorphsRS` left prohibition tails empty with no `DroppedItemRecord` on the create path.

## Resolution

- Read back collection membership via `_infl_feat_in_collection` after Add; return `True` only when the member GUID is present.
- On failure, `_report_adhoc_drop` / exec_skips with `WRITE_FAILED` detail (parity with #835 / #825).

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue837_adhoc_create_rest_rs_readback.py \
  tests/unit/test_issue132_adhoc_rest_rs_add.py \
  tests/unit/test_issue825_adhoc_late_rest_insert_readback.py \
  tests/unit/test_issue418_adhoc_exec_skips.py -q
```