*Saved verbatim by the main session from lex-verification's returned report.*

# Cycle 19 -- live verification (Ejagham Mini -> Target), branch 035-engine-gap-ledger

**Verdict: FAIL. The run did not reach a real verdict. The cycle-18 crash (CmAgentEvaluation) is fixed, but a new crash replaced it.**

**Setup**
- Worktree is clean and HEAD is `b1e6545ea3fa403c9095c5d3c18f7a934ef7b6c5`, as reported.
- flexicon imports from `D:\Github\_Projects\_LEX\flexicon\flexicon\__init__.py`.
- FieldWorks.exe was not running before either write.
- Only Ejagham Mini (read) and Target (write) were opened.
- No FieldWorks lock errors.

**Commands**
1. Restore: `restore_target('Target', <backup>)` from `tests/integration/harness/restore.py` (put `tests/integration` on `sys.path`). It completed, 11 files.
2. Preflight: `python debug/run_fullcopy_sweep.py --artifacts-dir <S>/artifacts --runtime-dir <S>/runtime preflight`. Result: MATCH, exit 0.
3. Project run: the same global flags, then `project --source "Ejagham Mini" --target Target --backup "<backup>" --baseline-sha256 41bc18b3... --intent baseline --exclude-categories "" --diagnostic-level normal --ws-mapping-mode full`. Process exit code 1.

**Artifacts**
- `S` = `C:/Users/thoua/AppData/Local/Temp/claude/d--Github--Projects--LEX-GramTrans/9df4a92b-f0dd-4098-b8ad-da99f1e6fe25/scratchpad/c19-live`
- Run artifact: `S/artifacts/Ejagham Mini.json`
- Logs: `S/cli.log`, `S/preflight.log`

**The new crash**
- `HarnessError: [R7] class 'CmCell' (object 7bf38df2-e180-4d74-ae16-df959a81eea6) is on no coverage floor list ... Add it to contracts/coverage-floor.json.`
- It is raised from the new `_out_of_scope` predicate (`run_fullcopy_sweep.py:528`), called from `compare.reconcile_objects` (`compare.py:283`).
- This is the intended fail-loud branch for a class on no floor list (cycle19-programmer-fix.md, "Unrostered-class finding"). The fix covered CmAgentEvaluation, but the real Ejagham Mini data contains CmCell, which is not rostered.
- CmCell is on no list in `coverage-floor.json`; only CmAgentEvaluation appears there (line 102).
- The fix needs one of two changes:
  - roster CmCell, and any other unrostered class, in `coverage-floor.json`;
  - make the predicate non-fatal for unrostered classes.
- Other unrostered classes may follow CmCell. The reconcile loop stopped at the first one.

**Acceptance table**

| Item | Result |
|---|---|
| (a) no crash; status/phase_reached | FAIL. Crash in reconcile. Artifact: `status: failed`, `phase_reached: restore_final`, error recorded under `census_after_second`. |
| (b) verdict/exit_code vs model | Artifact verdict VACUOUS, exit_code 4, process exit 1. This is a crash artifact, not a real verdict. |
| (c) out_of_scope per class | NOT OBTAINED. The accounting was never produced. |
| (d) ledger_explained_engine_gap = 0 | Not observed in a real accounting. `engine_gap_ledger` is empty: entries 0, matched {}, consumed {}, refusals [], stale [], issue_checks [], field_plane_ran false. `gh` appears 0 times in `cli.log`. |
| (e) bucket totals, CmDomainQ, field-plane findings vs 7,785 | NOT OBTAINED. |
| (f) lost_by_field and lost_ledger_eligible_by_field | NOT CHECKED. The census was not produced because of the crash. |
| (g) restore_final | Artifact `restore_evidence_final` shows the baseline sha256 `41bc18b3...`. I also re-restored Target myself afterwards, so it is at baseline. |

**Final state:** Target is RESTORED to baseline. `git status` in the worktree is empty. Nothing landed in the worktree, because `--artifacts-dir` and `--runtime-dir` pointed at scratch.

**Recommendation:** FIX ISSUES. Resolve the CmCell/unrostered-class handling, add a driver test using the real class roster from Ejagham Mini, and re-run.
