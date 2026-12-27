# Issue #806 — stratum drain non-RegularRule cast — lex-lead cycle 1 (final)

## Diagnosis

Open labeled P0/P1 without PR: none. Recent phon-rule exec_skips slices (#794–#804) each
had open `cursor/issue-*` PRs.

Selected **#806** (P2, #138 never-silent): `_drain_phon_rule_stratum_wiring` cast-only
`IPhRegularRule` and `continue`d on failure, so deferred stratum slots for
`PhMetathesisRule` (and other non-RegularRule targets) vanished without `Skip` /
`DroppedItemRecord`. Complements **#794** (drain resolution print-only misses).

## Resolution

- Add `_cast_phon_rule_for_stratum_wiring` (`IPhRegularRule` then `IPhMetathesisRule`).
- Add `_report_phon_rule_stratum_drain_failure` with sink precedence
  `context._dropped` → `context._exec_skips` → drain-local `dropped`.
- Report one loss per deferred slot when no cast succeeds.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue806_phon_rule_stratum_drain_cast.py \
  tests/unit/test_issue132_phon_rule_stratum_ra.py -q
```

**Verdict: GO** — refs #806 (phon-rule stratum drain cast + report).