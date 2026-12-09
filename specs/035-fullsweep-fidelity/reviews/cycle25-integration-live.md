# Cycle 25 -- integration of T073/T074/T075 and the live sweep

Date 2026-12-09. Branch `035-cycle24-integration`, cut from main `0187cca`, then
fast-forwarded to main. Main session: merges, gate, push, and this write-up.
lex-verification ran the live sweep and the exit-5 probe, one after the other.

## Verdict

* All three cycle-24 branches are merged and pushed. The gate and CI are green.
* T073's end-to-end sweep matches its expectations. **T074 is ticked**: its acceptance
  asks for a live CLI `project` run showing the OUT split and the "unseeded" key, and
  this run shows both.
* The run's verdict is UNEXPLAINED_LOSS, as expected, and it is attributed below.
  Nothing new turned up.
* One item is NOT VERIFIED live: T074(d), the unlisted-class path exiting 5 through the
  CLI. It is not an acceptance item and is covered hermetically.

## 1. Merges (all `--no-ff`, pushed `0187cca..5d6bff4` fast-forward, no force)

| Commit | What |
|---|---|
| `d16f2b8` | merge T075 baseline attribution (`899f316`), docs only |
| `ee239f2` | merge T073 template-furniture disposition (`1393cc4`) |
| `0bb3c95` | merge T074 artifact observability (`0494ca7`), with one conflict |
| `5d6bff4` | fix: T073+T074 integration (see 1.2) |

### 1.1 The predicted conflict

The one conflict was in `contracts/negative-controls.json`: the 4 FIELD-PLANE
`guard_module_hash` values. Both branches changed `debug/fullsweep/fieldplane.py`.

* Resolved by taking HEAD's side and re-recording with
  `python debug/run_fullcopy_sweep.py negative-controls` on the merged tree.
* All 19 guards still fail as intended.
* Only the 4 FIELD-PLANE hashes moved, to `f35c4ec0...`, which differs from both
  parents.

### 1.2 Auto-merged files, and one semantic gap

* `fieldplane.py`, `run_fullcopy_sweep.py`, `artifact-schema.md` and `quickstart.md`
  merged cleanly. T074's changed lines are byte-identical before and after the merge,
  and T073's lines are untouched.
* **Gap:** T074's `annotate_out_of_scope_reasons` built the per-class `reason` from
  `excluded_not_measurable` and `excluded_present_unmeasured` only. T073 added a fourth
  OUT list, `excluded_template_furniture_natural_key`, whose rows are `TemplateFurniture`
  objects. So CmDomainQ and CmPerson would have published `reason: ""`.
* **Fixed in `5d6bff4`**, with the test
  `test_t074_out_split_reason_covers_template_furniture_list`. It failed before the fix
  and passes after. The live run below confirms the fix on real data.
* Negative controls are unaffected by the fix.

### 1.3 tasks.md after the merges

T073 and T075 are ticked, T074 was unticked, and T076/T077 are present.

## 2. Gates

All tests ran with `PYTHONPATH="src;."`, because the editable install otherwise
imports `census.py` from the main checkout. The import path was checked.

| Check | Result |
|---|---|
| `pytest tests/unit -m "not integration and not requires_live_project"` | **6529 passed**, 74 skipped, 6 deselected, 13 xfailed, **0 failed**. That is 6457 on main, +62 from T073, +9 from T074, +1 from the fix. |
| `-k 038` | 1199 passed |
| Auto-close keyword scan of the 16 pushed commits | Clean. The pattern also covered the `Closes: #N` and `owner/repo#N` forms. |
| GitHub Actions `regression` run 48394356944 on `5d6bff4` | **success** (job `gate`) |

## 3. Live sweep: Ejagham Mini -> restored Target

**One run serves both T073 and T074.** T074's report suggested
`project "Ejagham Mini" --target Target --intent diagnostic`. That command is stale:
`--help` shows no positional source, and `--intent` only accepts `baseline|gate`.

The run used the cycle 19/20/23 invocation, so its numbers are comparable with those
cycles:

```
FLEXLIBS_REQUIRE_LIVE=1 python debug/run_fullcopy_sweep.py --artifacts-dir "%TEMP%/c25-live/artifacts" --runtime-dir "%TEMP%/c25-live/runtime" project --source "Ejagham Mini" --target Target --backup "backups/Target 2026-07-06 0218.fwbackup" --baseline-sha256 41bc18b3f1580f147d5788022d9e625068349f486cd0831eda038720f8bf0995 --intent baseline --exclude-categories "" --diagnostic-level normal --ws-mapping-mode full
```

**Environment.** Observed by lex-verification:
* `census.py` and `template_furniture.py` resolved to this worktree.
* flexicon resolved to the `D:\Github\_Projects\_LEX\flexicon` working tree, version
  4.13.0.
* HEAD was `5d6bff4` and the tree was clean, before and after.
* FieldWorks was not running.

**Run result.**
* The run took 148 s and the process exited 1.
* Status `failed`, verdict `UNEXPLAINED_LOSS`, `exit_code` 1, `phase_reached`
  `restore_final`, errors [].
* revision_pair: gramtrans `5d6bff4` (dirty False), flexicon `43ce68e` (dirty True).
* Artifact: `%TEMP%\c25-live\artifacts\Ejagham Mini.json`, sha256 `62f02f69...0192c`.
* `restore_evidence_final`: Target was restored from the pinned baseline, sha256
  `41bc18b3...`. residue_delta was 12 expected and 12 actual.

**Pre-restore step.** The pre-restore one-liner in the T073 report
(`from tests.integration.harness.restore import ...` with `sys.path` set to `.`)
failed with `ModuleNotFoundError: No module named 'tests.integration'`.
* `tests/` has no `__init__.py`. The repo's own scripts put `tests/integration` on the
  path and run `from harness.restore import restore_target`.
* The failure was harmless, because the harness restores Target itself (step (a) of
  every `project` run).

### 3.1 T073: `coverage.template_furniture` (PASS)

| Class | Observed |
|---|---|
| CmDomainQ | `NATURAL_KEY_MEASURED`, `per_owner_ordered_natural_key`. 1,792 domains compared; source = target = 1,792 domains. Questions 7,938 = 7,938. 0 domains only in source, 0 only in target. `counts_by_kind = {SOURCE_ONLY_WS: 9817}` and nothing else: no EXTRA_QUESTION, MISSING_QUESTION, TEXT_DIVERGENT or ORDER_DIVERGENT. Source-only alternatives: fr 15,983, es 11,872, zh-CN 8,426.|
| CmPerson | `NATURAL_KEY_MEASURED`, `guid_subset`. Persons 1 = 1. 0 items. |

* `coverage.reports_clean` is False.
* Coverage buckets: 14 attempted and clean, 26 attempted with findings, 38 never
  attempted.
* All of this is exactly what cycle24-synthesis-t073.md predicted. There is no en
  TEXT_DIVERGENT, so there is no contradiction with cycle 18.
* The SOURCE_ONLY_WS items are fr/es/zh-CN question text that the target's template
  lacks. Per ruling item 3, they are counted separately and are not asserted to be #305
  loss.

### 3.2 T074 acceptance (PASS for (a)-(c) live; (d) hermetic only)

* **(a)** `accounting.out_of_scope` lists 21 OUT classes, each with `count`,
  `floor_list`, `reason`, `present_in_target` and `absent_from_target`. **None has an
  empty reason.** CmDomainQ (7,938; present 0, absent 7,938) and CmPerson (1; present 1)
  carry `floor list: excluded_template_furniture_natural_key` and their floor reasons,
  which confirms the fix in `5d6bff4`.
  * CmDomainQ's "absent 7,938" is absence by GUID. Question GUIDs are minted per project.
    3.1 shows all 7,938 present by natural key.
  * The other 19 classes are on `excluded_present_unmeasured`.
* **(b)** `census.field_loss.lost_ledger_eligible_by_field` equals `"unseeded"`.
  `contracts/engine-gap-ledger.json` has 0 entries, so this is the expected value.
* **(c)** `reason` is `"12842 unresolved finding(s) (see .findings)"`. It is no longer
  the fixed two-cause template.
* **(d)** NOT VERIFIED live. The probe used an untracked copy of `contracts/`, with
  CmAgentEvaluation (8 instances in Mini) removed from `excluded_present_unmeasured`.
  * The run was refused before the unlisted-class check, in
    `_preflight_gate -> run_preflight -> load_pinned_fingerprint -> assert_tracked`.
    The error was `EvidenceProvenanceError [FR-149]`: the capability-expectation file is
    not under version control. The process exited 1 and wrote no artifact.
  * Target.fwdata's sha256 (`13c5a96f...`) and mtime were unchanged.
  * Reaching the path through the CLI would need a TRACKED modified floor. That is not
    worth a commit. (d) stays covered by
    `test_t074_unlisted_path_process_exit_matches_artifact` (process exit 5 equals
    artifact HARNESS_ERROR/5) and `test_t074_unlisted_failure_sets_verdict_and_exit_code`.

### 3.3 Against cycle 23 (same baseline, same flags; `c23-live` artifact re-read)

| Measure | Cycle 23 (`7f6254c`) | Cycle 25 (`5d6bff4`) | Delta | Cause |
|---|---|---|---|---|
| accounting total | 15,142 | 15,142 | 0 | |
| out_of_scope | 217 | 8,156 | +7,939 | CmDomainQ 7,938 + CmPerson 1, now on the T073 list |
| unaccounted (TOTAL-ACCOUNTING) | 13,037 | 5,099 | -7,938 | CmDomainQ is no longer unaccounted |
| already_present_equal_payload_verified | 401 | 400 | -1 | CmPerson |
| transferred_equal_payload | 1,487 | 1,487 | 0 | |
| findings | 20,780 | 12,842 | -7,938 | the CmDomainQ absence findings |
| NO-EXTRA | 206 (72 CmTranslation + 134 RIE) | 206 (72 + 134) | 0 | T075 |
| CATEGORY-COVERAGE | 12 categories | the same 12 | 0 | T075/T076 |
| PLAN-CONSERVATION | fail, planned 329 / accounted 2,134 | identical | 0 | counter folding (T075 section 2, item 6) |

**Note on TOTAL-ACCOUNTING.** The verification report compared cycle 23's 13,037 with
this run's 15,142 and called it growth of 2,105. That misreads the numbers: 13,037 was cycle 23's
**unaccounted** count, and 15,142 is the total in both runs. Every delta in the table
is exactly the CmDomainQ/CmPerson move. T073 changed nothing else in plane 1.

### 3.4 Where the remaining UNEXPLAINED_LOSS comes from

The same causes as in cycle 23. Nothing was chased this cycle.

Unaccounted by class, top 6 (observed): CmSemanticDomain 1,792, CmAnthroItem 859,
PunctuationForm 586, WfiMorphBundle 494, WfiAnalysis 278, ReversalIndexEntry 135.

Attributed so far:
* **NO-EXTRA / T075:** ReversalIndexEntry 134/135 is a harness gap (T076/T077), and the
  72 CmTranslation are a new defect, tracked as #313 (CmTranslation GUIDs).
* **#305 (writing systems not created):** 4,595 of this run's 4,698 ws-alternatives
  findings carry subtype `unmapped-writing-system-with-no-skip-record`. Tallied by
  alternative: fr 4,368, es 3,789, zh-CN 2,183, etu-fonipa 122, etu-x-Eastern 96. That
  matches T075 item 8. The same fr/es/zh-CN set appears as the CmDomainQ SOURCE_ONLY_WS
  items in 3.1.
  * The other 103 are NOT #305 and are not attributed here: 102 `content-mismatch`
    (mostly en and etu alternatives) and 1 `leading-or-trailing-whitespace`.
* **#306 (custom fields):** hidden under CATEGORY-COVERAGE `custom_fields`.

NOT attributed by this cycle: the class-level unaccounted rows above, apart from RIE.
Earlier cycles left the CmSemanticDomain object-level absence and its Questions
finding unattributed (cycle20-verification-live.md). The roll-up of the 5,099 belongs
to T035.

## 4. Open and handed on

* T074(d) live exit 5: see 3.2. Hermetic only.
* T074 QC P2s, deferred as recorded in cycle24-programmer-t074.md:
  * The `failure_reason` harness_error branch is unreachable.
  * Sibling HarnessError raises do not set the verdict at the raise site.
  * `assert_object_plane_only` checks top-level keys only.
* The T073 report's restore one-liner is wrong. The working form is
  `sys.path.insert(0, 'tests/integration'); from harness.restore import restore_target`.
* The T073 P3s and the 038 integration snapshots still carry two CmDomainQ/CmPerson
  rows. They are unchanged (see cycle24-synthesis-t073.md).
* The cycle-15 1,785 "both-differ" Questions order finding stays with #305 or the
  field-plane owner. This run found 0 ORDER_DIVERGENT items by natural key.
  * **Caveat:** the transfer has no CmDomainQ create site, and 0 questions are present
    by GUID. So the target's questions are the restored baseline's own template, and
    this result compares the source template with the baseline template. **It does not
    show that the transfer preserves order, and it is not evidence about #305 either
    way.**
