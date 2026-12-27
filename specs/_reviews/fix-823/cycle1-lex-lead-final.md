# Issue #823 — create-time rule RHS RC Add read-back — lex-lead cycle 1 (final)

**Verdict: GO**

## Scope

`_phon_rule_apply_body` create-time loop over `_RULE_RC_ATTRS` now read-backs `new_rc.Add(tgt_item)` with `_infl_feat_in_collection` before treating the wire as successful. Silent no-ops and failed read-backs report via `_report_dropped_rule_ref(..., context=context)` (dual sink per #392).

## Checks

- Bounded change: one wiring block, mirrors #821 late-pass pattern and #132 allomorph guard.
- Does not alter resolution / rule-feature creation paths; only post-Add evidence.
- Unit tests cover no-op Add → exec_skips and regress raising Add → dropped.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue823_create_rule_rc_add_readback.py \
  tests/unit/test_052_phon_rule_rc_idempotency.py -q
```