# Issue #853 — apply_alignment AnalysesRS Add read-back — lex-lead cycle 1 (final)

## Diagnosis

No open **P0/P1** bugs without PRs (**#22** / **#305** are feature-scale; **#319** / **#456** are `ready-for-human`). Self-filed **#853** — `wordforms.apply_alignment` used `texts._safe(seq.Add)` so raised Adds were DEBUG-only and silent no-ops passed (**#470** covered unresolved tokens only).

## Resolution

- Add `_iter_analyses_rs_members` / `_analyses_rs_has_member` read-back.
- `_try_append_analyses_rs_member`: post-Add membership check; `WRITE_FAILED` via texts drop/`exec_skips` sink; log-only when Add raised but read-back confirms (#111 parity).

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue853_alignment_add_readback.py \
  tests/unit/test_segment_alignment.py \
  tests/unit/test_issue470_alignment_exec_skips.py -q
```

**Verdict: GO** — Fixes #853; refs #132 / #470.