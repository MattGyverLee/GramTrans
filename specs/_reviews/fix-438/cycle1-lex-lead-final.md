# Issue #438 — PhNCSegments exec_skips sink — lex-lead cycle 1 (final)

**Verdict: GO**

## Issue selection

No open **P0/P1** bugs lack an unfixed open PR on `main` (#318/#307 on **#343**; #22 epic; #305 human-only; **#378–#436** on open fix PRs). Filed and fixed new **P2** **#438** — remaining **#138** visibility gap for key-matched `PhNCSegments` `SegmentsRC` losses when only `context._exec_skips` is wired.

## Diagnosis

Issue **#132** added `_try_add_nc_segments_rc_member` and unresolved-member `DroppedItemRecord` reporting, but both paths only wrote when `context._dropped` (or an explicit `dropped` list) was present. Harnesses and partial Move fakes that wire `_exec_skips` without `_dropped` still logged warnings with no `RunReport` entry — the same sink class as **#432** / **#436**.

## Resolution

- `_report_nc_segments_drop`: prefer `context._dropped`, else `Skip(DEPENDENCY_UNRESOLVED)` on `context._exec_skips` (`NATURAL_CLASSES`), else explicit `dropped`.
- Route `_try_add_nc_segments_rc_member` Add failures and `_wire_matched_nc_segments` unresolved phonemes through the helper; thread `context` into the Add helper.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue438_nc_segments_exec_skips.py \
  tests/unit/test_issue132_nc_segments_add.py -q
```

NOT live-verified (host-free unit tests only).

Closes #438. Refs #132, #138.