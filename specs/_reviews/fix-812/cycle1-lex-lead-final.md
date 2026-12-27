# Issue #812 — late allomorph repair exec_skips sink — lex-lead cycle 1 (final)

**Verdict: GO**

## Scope

`_repair_one_allomorph` / `_try_wire_allomorph_stem_name_ra` losses during the #134 late pass now route through `_report_moform_late_drop` with `context` threaded from `_repair_allomorph_refs`, so `dropped=None` + `context._exec_skips` harnesses record a `Skip` instead of silent loss.

## Checks

- Bounded change: one reporter, context threaded through existing late allomorph repair call chain, one unit test.
- Precedence matches #808 adhoc / #810 template late repair (`dropped` when wired, else `exec_skips`).
- Category `STEMS`, reason `DEPENDENCY_UNRESOLVED`, field name in detail.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue812_allomorph_late_repair_exec_skips.py \
  tests/unit/test_issue134_med_ref_repair.py -q
```