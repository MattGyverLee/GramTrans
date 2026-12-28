# Issue #851 — owned `_link_resolved_item` Add read-back — lex-lead cycle 1 (final)

## Diagnosis

No open **P0/P1** bugs without PRs; **#319** / **#456** are `ready-for-human`. Self-filed **#851** — closure reproduce paths (`PhoneEnvRC`, `PositionRS`, `InflectionClassesRC`, APR member lists) call `owned._link_resolved_item`, which treated any non-raising `Add` as success. Late allomorph repair already read-backs the same fields (`categories._repair_one_allomorph`).

## Resolution

- Add `_coll_has_resolved_member` (identity or GUID read-back).
- `_link_resolved_item`: idempotent early return when already present; post-Add read-back; `WRITE_FAILED` via `_drop_failed_write` when absent; log-only when Add raised but read-back confirms (partial-apply parity #111).

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue851_link_resolved_readback.py \
  tests/unit/test_issue316_failed_links_reported.py \
  tests/unit/test_issue408_owned_exec_skips.py \
  tests/unit/test_allomorph_hung_data.py -q
```

**Verdict: GO** — Fixes #851; refs #132 / #138.