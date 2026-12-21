# Issue #388 — lex-lead cycle 1 (final)

## Diagnosis

**Issue selection:** No open **P0** bugs. Open **P1** without an open PR: **#22** (conflict-mode epic — not a bounded fix); **#318** / **#307** covered by open **#343**; **#305** is `ready-for-human`. Selected **#388** (P2 never-silent / **#138** dropped-record sink slice).

`_record_update_scalar_failure` and `_record_enrichment_pass_failure` only wrote `DroppedItemRecord` when `dropped` was wired. With `dropped=None`, Move logged a Warning and the failure never reached `RunReport` — the same sink gap as **#386** (affix-template slot `Add`), except the UPDATE overwrite loop already folds returned `Skip` instances into `extra_skips` (no `exec_ctx` yet).

## Resolution

- When the collector is absent, both helpers return a `Skip(DEPENDENCY_UNRESOLVED)` with the same reason text as the drop record.
- `_execute_update_semantic` accumulates those skips and returns them (still prefers `DroppedItemRecord` when `dropped` is present).

## Verification

- `tests/unit/test_issue132_update_scalar_failure.py`
- `tests/unit/test_issue132_update_enrichment_failure.py`
- `tests/unit/test_issue388_update_drop_sink.py` (new)

**Verdict: GO** — fixes **#388**; refs **#138** / **#132**.