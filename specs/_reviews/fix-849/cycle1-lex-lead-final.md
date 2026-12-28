# Issue #849 — closure inflection-class owner Add read-back — lex-lead cycle 1 (final)

**Verdict: GO**

## Issue selection

No open **P0/P1** bug without an open PR (#22, #305 human-only; #319/#456 ready-for-human; #837–#847 have open PRs). Filed and fixing **#849** — `resolve_or_create_inflection_class` swallowed `InflectionClassesOC`/`SubclassesOC` `Add` failures and returned a free-floating class with no drop/skip (#132/#593 sibling).

## Diagnosis

The R5 closure path used `except (AttributeError, TypeError): pass` after `owner_coll.Add(new_ic)`, so silent no-ops and binding rejections left affix MsEnv wiring believing the class existed under its owning POS.

## Resolution

- Read back membership via `_collection_already_has` after `Add`; return the class only when the GUID is present on the owner collection.
- On failure, `_report_closure_inflection_class_drop` / exec_skips with `WRITE_FAILED` detail (#839 parity).

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue849_inflection_class_add_readback.py \
  tests/unit/test_038_pos_natural_key_call_site_sweep.py::test_inflection_class_lands_under_the_reused_owner \
  tests/unit/test_028_affix_msenv_reproduction.py::test_infl_class_create_under_owning_pos_guid_preserved -q
```