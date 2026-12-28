# Issue #863 — APR AdhocCoProhibitionsOC Add read-back — lex-lead cycle 1 (final)

## Diagnosis

No open **P0/P1** bugs without PRs; **#319** / **#456** are `ready-for-human`. Self-filed **#863** — `owned._reproduce_one_apr` treated any non-raising `AdhocCoProhibitionsOC.Add` as success while member wiring continued, leaving a detached APR with no `DroppedItemRecord` (same silent no-op class as #851/#859 collection read-back slices).

## Resolution

- Add `_adhoc_co_prohibitions_has_apr` (GUID/identity read-back).
- Split factory create from owner `Add`; post-Add read-back; `WRITE_FAILED` / Add-failure drops via `_append_owned_drop` and `ctx._exec_skips`; log when Add raised but read-back confirms (#111 partial-apply parity).

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue863_apr_adhoc_oc_readback.py \
  tests/unit/test_allomorph_hung_data.py \
  tests/unit/test_issue408_owned_exec_skips.py -q
```

**Verdict: GO** — Fixes #863; refs #132 / #138.