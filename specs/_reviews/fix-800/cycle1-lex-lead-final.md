# Issue #800 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bugs without an open PR:** none.
- **Open P2 bugs without PR:** #319 (PR #775 partial), #456 (infra/human); recent #138 slices #794/#796/#798 already on open PRs.
- **Chosen:** **#800** (P2, `#138` never-silent slice): `_phon_rule_apply_body` constraint pre-pass only `print`ed missing `FeatureRA` and `FeatConstraintsOS` create failures.

## Diagnosis

NC constraint pre-pass created hollow `PhFeatureConstraint` objects or skipped create entirely while logging to stdout. Exec-skips-only harnesses and `_NullReportSink` export runs never recorded the loss.

## Resolution

- Add `_report_phon_constraint_prepass_drop` dual sink (`PHONOLOGICAL_RULES` / `DEPENDENCY_UNRESOLVED`).
- Route missing `FeatureRA` and create `RuntimeError` through it with `_dropped_list` + `context`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue800_phon_constraint_prepass_exec_skips.py -q
```

**Verdict: GO** — refs **#800**, **#138**.