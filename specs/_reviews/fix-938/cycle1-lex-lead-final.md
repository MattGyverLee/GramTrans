# Issue #938 — phon-rule target.Object GUID read — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bugs without an open PR:** none.
- **Open labeled bugs:** #319 / #456 `ready-for-human` (ineligible).
- **In-flight:** #936 on open PR #937 (wordforms symmetric slice).
- **Chosen:** **#938** (P2, `#138` never-silent): `categories._target_object_by_guid` swallowed `target.Object(guid)` read failures and phon-rule RHS wiring mislabeled them as **absent from target**.

## Diagnosis

`except Exception: return None` on `target.Object` made COM/host failures look like a missing copied referent. `_report_dropped_rule_ref` default reason blamed target absence.

## Resolution

- Report read failures on `target.Object` via `_report_phon_rule_drop_sink`.
- Return sentinel `_TARGET_GUID_READ_FAILED`; `_resolve_rule_rc_item` returns without absent reporting.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue938_phon_target_guid_read_exec_skips.py -q
```

**Verdict: GO** — refs **#938**, **#138**.