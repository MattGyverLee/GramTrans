# Issue #36 cycle 2 - live verification

Live: yes (FLEXLIBS_REQUIRE_LIVE=1, PYTHONPATH=<wt>/src). Write target: Target only,
restored from backups/Target 2026-07-06 0218.fwbackup before every run. Source: Mbugwe Lizzie (read-only).
Commands: `python debug/issue36_live.py restore | before | run [r1|r3] | after | counts <proj>`
(scratch only; logs debug/issue36_r1.log, _r2.log, _r3.log). No src/tests edits, no commit/push/stash.

## R1 normal path (STEM_NAMES + GRAM_CATEGORIES): [PASS]
BEFORE: pos=False sn_in_pos=False sn_anywhere=False
Plan: `[PLAN]   gram_categories 41`, `[PLAN]   stem_names 1`; owner POS 923e5aed... is action 15,
`[PLAN] 41 stem_names c1724868-...` is last (POS ordered before stem name). skips: [].
AFTER (Target re-opened read-only): pos=True sn_in_pos=True sn_anywhere=True.

## R2 STEM_NAMES only, no-regression: [PASS]
Plan identical to cycle 1: `[PLAN] === actions by category (total=1) ===`, `stem_names 1`,
no gram_categories action, skips []; report STEM_NAMES added=1, closure_pulled_in=0.
AFTER: pos=False sn_in_pos=False sn_anywhere=False.
False success (follow-up B) reproduced: report says added=1 but Target has nothing. Quoted log line:
"execute: leaf-dispatch counts attempted=1 succeeded=1 failed=0 vs len(plan.actions)=1 (RunReport is
built from the PLAN, so swallowed write failures do NOT reduce the reported 'added' count)".

## R3 inflectable/exception features: [PASS] (with caveat)
R1 excludes POS_INFLECTABLE_FEATS, so the check needed a dedicated run (GRAM_CATEGORIES,
POS_INFLECTABLE_FEATS, EXCEPTION_FEATURES, INFLECTION_FEATURES, FEATURE_STRUCT_TYPES) on a freshly restored Target.
Plan: gram_categories 41, inflection_features 9, pos_inflectable_feats 6, feature_struct_types 5;
no exception_features actions. Source Mbugwe Lizzie: 46 POS, 6 InflectableFeatsRC links.
Target before: 46 POS (restored backup), 0 links; after: 6 links, 46 POS. Counts match (6=6).
Caveat: source has no exception-feature items (no plan action; BearableFeaturesRC=0), so exception
path is not exercised live; only unit-level covered.

## Cleanup
Target was restored after the last run (verified pos=False sn_anywhere=False). Restored-equivalent.

## Note
The two unit failures the programmer left (test_dependencies_returns_empty_tuple in
exception_features and pos_inflectable_feats test files) are stale assertions, not live issues.
