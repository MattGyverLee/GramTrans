# Issue #808 — adhoc late repair exec_skips sink — lex-lead cycle 1 (final)

**Verdict: GO**

## Scope

`_repair_adhoc_prohib_chain` absent-member reporting during the #134 late pass now routes through `_report_adhoc_drop` with `context` threaded from `_run_late_rule_ref_repair_pass`, so `dropped=None` + `context._exec_skips` harnesses record a `Skip` instead of silent loss.

## Checks

- Bounded change: two call sites, one nested helper, one unit test; no behavior change when an explicit `dropped` list is supplied (`test_issue134_late_rule_refs.py` unchanged).
- Precedence matches existing adhoc reporting (#418/#420); does not subsume open #765 throwaway-`dropped=[]` precedence work on `_report_adhoc_drop` itself (late pass already passes `context._dropped`, not a throwaway list).
- Regression surface: `ADHOC_COMPOUND_RULES` category, `DEPENDENCY_UNRESOLVED`, member GUID in detail.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue808_adhoc_late_repair_exec_skips.py \
  tests/unit/test_issue134_late_rule_refs.py -q
```