# Issue #827 — late adhoc First*RA read-back — lex-lead cycle 1 (final)

**Verdict: GO**

## Scope

`_repair_adhoc_prohib_chain` late FirstAllomorphRA / FirstMorphemeRA repair now routes through `_try_wire_adhoc_first_ra` and confirms the head reference GUID on read-back before incrementing `writes`. Silent no-ops and failed read-backs report via `_report_adhoc_drop` / exec_skips (same never-silent pattern as #825 on RestOf*RS Insert).

## Checks

- Bounded change: one block in the existing late adhoc repair helper; reuses create-path reporter.
- Does not alter RestOf*RS insert logic (sibling #825); only First*RA head assign.
- Unit tests cover no-op setter → dropped and exec_skips-only harness.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue827_adhoc_late_first_ra_readback.py \
  tests/unit/test_issue134_late_rule_refs.py -q
```