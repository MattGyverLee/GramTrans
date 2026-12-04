# Issue #36 cycle 1 - live verification

**Verdict: [FAIL]** (live run happened; the claim did not hold)
Live: yes, FLEXLIBS_REQUIRE_LIVE=1, real Target. Write target: Target only.

## Source selection
Neither `Mbugwe LizzieHC practice` nor `Ejagham Mini` (nor Ejagham Full, Sena 3,
Esperanto, Ngoreme FLEx) has any IMoStemName (recursive StemNamesOC walk = 0).
Grep of all fwdata found others. Used `Mbugwe Lizzie` (read-only, no lock):
- owner POS "Preposition" 923e5aed-d84a-48b0-9b7a-331c1336864a
- stem name "reduplicated" c1724868-9eeb-4e32-a5f7-f01e752d5260

## Commands (cwd worktree; env FLEXLIBS_REQUIRE_LIVE=1 PYTHONPATH=<worktree>/src)
- python debug/issue36_live.py restore   (restore_target, backups/Target 2026-07-06 0218.fwbackup)
- python debug/issue36_live.py before / run / after
- run = full_run.run_full_transfer("Mbugwe Lizzie","Target",<Target path>,
  exclude=all categories except STEM_NAMES); log: debug/issue36_run.log

## BEFORE (Target)
pos=False, sn_in_pos=False, sn_anywhere=False

## Plan (quoted)
[PLAN] === actions by category (total=1) ===
[PLAN]   stem_names 1
[PLAN] 0 stem_names c1724868-...
skips: [] ; per_category STEM_NAMES: added 1, closure_pulled_in 0
No GRAM_CATEGORIES action. The owner POS was NOT pulled in or ordered first.

## AFTER (re-opened Target, read-only)
pos=False, sn_in_pos=False, sn_anywhere=False
(a) FAIL owner POS absent. (b) FAIL stem name absent. (c) FAIL no POS in plan.

## Root cause
`preview._walk_verified_closure` -> `categories.closure_dependencies_for`
consults ONLY `CLOSURE_EDGES_VERIFIED`; it never reads `LEAF_CATEGORIES[..]
["dependencies"]` (docs at categories.py ~16695 say so explicitly). The
programmer's report concluded "no registry entry needed" - wrong. The new
`stem_names_dependencies` is dead code on the real path. The 4 unit tests pass
only because they call `closure.walk` with the producer directly.
Fix needed: register a CLOSURE_EDGES_VERIFIED row (new/appropriate
DependencyKind, category STEM_NAMES, dependency_category GRAM_CATEGORIES, with
verified_by evidence), plus a plan-level test.

## Second defect seen (pre-existing, unchanged)
Report says `added: 1` for the stem name while Target has none:
`stem_names_execute_action` returns None when the owner POS is missing
(categories.py ~3280, "dependency unresolved") and that is counted as added.
Silent false success.

## Pre-fix contrast
Identical to the observed post-"fix" behaviour (the edge is never consulted).

## Cleanup
Target left in restored-equivalent state (nothing persisted; verified AFTER).
No source files edited; scratch only in debug/issue36_live.py, debug/issue36_run.log.
No commit/push/stash.
