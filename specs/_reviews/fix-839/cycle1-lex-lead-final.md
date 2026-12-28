# Issue #839 — reference collection Add read-back — lex-lead cycle 1 (final)

**Verdict: GO**

## Issue selection

No open **P0/P1** bug without an open PR (#22, #305 human-only; #319/#456 ready-for-human; #837 has open PR #838). Filed and fixing **#839** — `_add_resolved_to_reference_collection` counted success without post-`Add` collection read-back (#837 fixed the same silent no-op on adhoc `RestOf*RS`).

## Diagnosis

The shared helper returned after `owner_coll.Add(resolved)` when Add did not raise, so LCM/pythonnet silent no-ops on GenresRC / DoNotPublishInRC / other reference collections left links off the owner with no `DroppedItemRecord` (#132 batch 2 only recorded raising Add failures).

## Resolution

- Read back collection membership via `_collection_already_has` after Add; return without a drop only when the resolved GUID is present.
- On failure, `_report_ref_collection_add_drop` / exec_skips with `WRITE_FAILED` detail (parity with #835 / #837).
- When Add raises but read-back shows the member present, log warning only (#111 parity).

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue839_ref_collection_add_readback.py \
  tests/unit/test_issue132_ref_collection_add.py \
  tests/unit/test_issue448_apply_child_refs_exec_skips.py -q
```