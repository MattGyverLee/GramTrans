# Issue #867 — enrichment UNOWNED_THEN_ADD read-back — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22/#305 are enhancements; read-back stack #837–#866 on open PRs).
- **Only open labeled bug #319:** already fixed on `main` (PR #369); left open for human live check.
- **Filed and fixed this run:** **#867** (P2, **#132**/**#138**) — `_create_collection_child` treated silent `live.Add` as success.

## Diagnosis

UPDATE enrichment creates POS-owned children via `live.Add` for `UNOWNED_THEN_ADD` and `OWNER_TAKING` factory fallbacks. #865 closed the same hole on `owned._create_owned_child` only. Silent no-ops still incremented `added` and skipped drops.

## Resolution

- Add `_coll_has_live_member` read-back helper in `transfer.py`.
- `_create_collection_child` returns `(None, reason)` when membership is absent after Add.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue867_enrichment_collection_child_readback.py -q
```

**Verdict: GO** — closes **#867**; refs **#132**, **#865**.