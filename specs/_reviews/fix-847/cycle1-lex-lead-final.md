# Issue #847 — PhNCSegments SegmentsRC silent no-op drop — lex-lead cycle 1 (final)

## Diagnosis

**Issue selection:** No open **P0/P1** bugs without an open PR. Open labeled bugs **#319** / **#456** are `ready-for-human`. **#845**–**#843** silent-Add slices have open PRs. Selected bounded **#132** gap: `_try_add_nc_segments_rc_member` already read-backs after `Add` (issue #132) but returned `False` without `_report_nc_segments_drop` when `Add` did not raise and membership was still absent — only the raising path reported.

## Resolution

- On read-back miss after a non-raising `Add`: warning log + `WRITE_FAILED` through `_report_nc_segments_drop` (drop list or `exec_skips`, issue #438).
- Extend unit tests: noop `Add` double in `test_issue132_nc_segments_add.py` and `test_issue438_nc_segments_exec_skips.py`.

## Verification

- `pytest tests/unit/test_issue132_nc_segments_add.py tests/unit/test_issue438_nc_segments_exec_skips.py`

**Verdict: GO** — refs #847.