# Issue #843 — LexReference TargetsRS Add read-back — lex-lead cycle 1 (final)

**Verdict: GO**

## Issue selection

No open **P0/P1** bug without an open PR (#22, #305 human-only; #319/#456 ready-for-human; #837/#839/#841 have open PRs). Filed and fixing **#843** — `_try_add_lex_rel_targets_rs_member` counted success without post-`Add` `TargetsRS` read-back (#839 fixes the same silent no-op on generic reference collections).

## Diagnosis

The helper returned `True` after `rel.TargetsRS.Add(member)` when Add did not raise, so LCM/pythonnet silent no-ops left lexical relations empty or partial with no `DroppedItemRecord` (#422 only routed *raising* Add failures to `exec_skips`).

## Resolution

- Read back membership via `_collection_already_has` on `TargetsRS` after Add; return `True` only when the member GUID is present.
- On failure, `_report_lex_rel_drop` / exec_skips with `WRITE_FAILED` detail (parity with #839).
- When Add raises but read-back shows the member present, log warning only (#111 parity).

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue843_lexrel_targets_rs_readback.py \
  tests/unit/test_issue132_lexrel_targets_rs_add.py -q
```