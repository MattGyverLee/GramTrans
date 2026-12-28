# Issue #869 — MsEnv FeatureSpecsOC read-back — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (#22/#305 are enhancements; #837–#868 read-back stack on open PRs).
- **Open labeled bugs:** #319 (fixed on `main`, human live check); #456 (ready-for-human MCP infra).
- **Filed and fixed this run:** **#869** (P2, **#138**/**#132**) — `owned._reproduce_msenv_features_oa` treated silent `FeatureSpecsOC.Add` as success.

## Diagnosis

After wiring `FeatureRA`/`ValueRA`, the MsEnv leg called `FeatureSpecsOC.Add` and set `landed = True` when no exception was raised. Silent LCM/pythonnet no-ops left morphosyntax feature specs off the target structure with no `_drop_msenv_spec` line.

## Resolution

- Add `_coll_has_resolved_member` read-back helper in `owned.py` (same contract as #865/#867 slices).
- After `FeatureSpecsOC.Add`, confirm closed-value membership; on failure emit `_drop_msenv_spec` and skip `landed`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue869_msenv_feature_specs_add_readback.py \
  tests/unit/test_028_msenv_feature_struct.py -q
```

**Verdict: GO** — closes **#869**; refs **#138**, **#307**.