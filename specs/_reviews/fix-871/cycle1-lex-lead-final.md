# Issue #871 — categories FeatureSpecsOC read-back — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none.
- **Open labeled bugs:** #319 (fixed on `main`, human live check); #456 (ready-for-human MCP infra); #869 has open PR #870.
- **Filed and fixed this run:** **#871** (P2, **#138**/**#132**) — `_add_closed_value` / `_add_complex_value` treated silent `FeatureSpecsOC.Add` as success.

## Diagnosis

After wiring `FeatureRA`/`ValueRA` (or `ValueOA`), the feat-struc helpers called `FeatureSpecsOC.Add` and returned success when no exception was raised. Silent no-ops left inflection / owner feature specs off the target with `_apply_feat_struc_rows` unaware (no `on_failure`).

## Resolution

- Add `_coll_has_resolved_member` in `categories.py` (same contract as #869 owned slice).
- After `FeatureSpecsOC.Add`, confirm closed/complex value membership; on failure return `False` / `None`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue871_categories_feat_specs_add_readback.py \
  tests/unit/test_033_affix_msa_guid_inflfeats.py \
  tests/unit/test_issue137_reference_forms_featstruc.py -q
```

**Verdict: GO** — closes **#871**; refs **#138**, **#869** (sibling slice).