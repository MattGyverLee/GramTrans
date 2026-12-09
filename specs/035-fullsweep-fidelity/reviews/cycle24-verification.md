*Saved verbatim by the main session from lex-verification's returned report.*

# Cycle 24 -- lex-verification, T073 (CmDomainQ / CmPerson census scope)

Branch `035-t073-census-scope` (HEAD 9406bee, work commit abb5d53). No tracked file edited, nothing committed. Nothing written to any FieldWorks project. `Target` was never opened. No transfer, restore or `project` sweep was run. The only opens were read-only: Ejagham Mini and `Mbugwe LizzieHC practice`, via `FP.open_project_readonly`, the same open path as `gather_field_plane_side`. FLExToolsMCP was disconnected. Scratch is in `..\t073-scratch` (`v_b.py` and `b_out.txt` are the B probe and its output). The temporary worktree `wt-abb5d53` was removed with `git worktree remove` and is gone from `git worktree list`. One scratch test file was briefly copied into `tests/unit/` to check import resolution, then deleted. `git status` shows only `reviews/cycle24-qc.md`, untracked and not mine.

**Verdicts:** A PASS. B PASS. C NOT VERIFIED, as instructed.

## A. Offline

**A1. Unit gate: PASS**

```
python -m pytest tests/unit -q -p no:cacheprovider -m "not integration and not requires_live_project"
6517 passed, 74 skipped, 6 deselected, 13 xfailed in 128.98s
```

- The count of FAILED/ERROR lines is 0 in both this run and `baseline-main.txt`. The ID diff is empty.
- Baseline is 6457 passed with the same skips, deselects and xfails. 6517 = 6457 + 60 new tests, which matches the programmer's claim.

**A2. 038 tests: PASS**

```
python -m pytest tests/unit -q -p no:cacheprovider -k 038
1199 passed, 5411 deselected
```

**A3. abb5d53 green on its own: PASS**

In a temporary worktree at abb5d53 (`git log -1` printed `abb5d53 feat(035): T073 ...`), I ran `-m "not integration and not requires_live_project" -k "035 or 038"`. Result: `2683 passed, 2 skipped, 3925 deselected`, no failures.

Caveat I found about import resolution:
- The editable install of `gramtrans` points at the main checkout (`D:\Github\_Projects\_LEX\GramTrans\src`, 0187cca, pre-T073). A bare `python -c "import gramtrans"` therefore resolves to the wrong tree.
- Under pytest, the test setup puts the worktree's own `src` on the path. A throwaway test printed `CENSUS ...\035-t073-census-scope\src\gramtrans\Lib\census.py 78`.
- So the in-pytest results above test the branch code. For any ad hoc script, use `PYTHONPATH=src` (I did for A5 and B).
- I did not separately print the import path inside the abb5d53 worktree. The same pytest mechanism applies there.

**A4. Negative controls: PASS**

- The recorder (`python debug/run_fullcopy_sweep.py negative-controls`) rewrites the file, so I did not run it.
- The check path is `guards.negative_control_result(guard, controls)`, run by `test_every_recorded_control_is_current_against_its_own_modules`.
- Running `-k "every_recorded_control_is_current or durable_artifact_records or negative_control"` gave `108 passed, 2 skipped`. Every recorded module hash matches the committed sources. These tests are also inside the A1 gate.

**A5. derive_class_list on the branch tree: PASS**

Run with `PYTHONPATH=src`, which confirmed `census.__file__` is the worktree's.

```
len(cl.required_classes) = 78                    # CP-1 distinct required classes
derivation_check = {'performed': True, 'result': 'match', 'derived_class_count': 80,
                    'in_inventory_not_in_floor': [], 'in_floor_not_in_inventory': []}
provenance.in_scope_class_count = 78
REQUIRED_CLASS_COUNT = 78
CmDomainQ / CmPerson in cl.classes: neither (False / False)
```

- The artifact `required_class_count` and the entry/row count are 80, not 78. That is 78 required plus the 2 `excluded_not_measurable` classes (MoForm, MoMorphSynAnalysis).
- This matches the census.py comment and the programmer's "78 required / 80 rows". "Required count 78" holds for `required_classes` and `REQUIRED_CLASS_COUNT`. The row count is 80 by design (invariant 1).

## B. Read-only live

**B1. Reproduce the Mini probe: PASS**

I used the committed `extract_template_inputs` after `FP._enumerate_objects`, with a `FieldReader` on the same open.

```
Ejagham Mini stats: CmDomainQ {questions_enumerated 7938, reached 7938, unreached 0}; CmPerson {persons_enumerated 1}; errors []
Mini domains 1792, questions 7938,
persons {'5d543e4f-50d7-41fe-93a7-cf851c1d229e': {'Name': {'en': 'Default User'}}}
Question ws: en 7938, es 5929, fr 7933, zh-CN 4384
```

- The ruling's per-domain figure was 1,785; here it is 1,792 domains. The programmer noted the same (1,792). The 1,785 in the ruling and tasks.md was the owning domains that actually have questions. I did not verify that explanation separately.
- Per-field ws counts, as the programmer predicted, include ExampleWords (en 7825, es 5793, fr 7817, zh-CN 4040) and ExampleSentences (en 241, es 150, fr 233, zh-CN 2).

**B2. Non-trivial live exercise of the pure measures: PASS**

Mini vs Mini, expect zero items:

```
CmDomainQ: comparisons 1792, authored_not_carried 0, domains_clean 1792/1792, counts_by_kind {}
CmPerson:  comparisons 2, authored_not_carried 0
```

Source = Mbugwe LizzieHC practice, target = Ejagham Mini. This measures two different projects and is not a transfer.

Mbugwe inputs:
- 7938 questions in 1792 domains.
- 6 persons.
- Question ws: en 7938, swh 7565.

```
CmDomainQ: comparisons 1792; authored_not_carried 3610
  TEXT_DIVERGENT 1008, SOURCE_ONLY_WS 2602 (swh alternatives 9392); domains_clean 56/1792
  stats: target_only_ws_domain_fields 3714 (counted, not itemised); no count/order items
CmPerson: comparisons 7; authored_not_carried 6
  EXTRA_PERSON 5, PERSON_NAME_CHANGED 1
```

- EXTRA_PERSON fires (5). The 6th Mbugwe person reuses the stock GUID `5d543e4f-...` but is named "Emmanuel Shishe" against Mini's "Default User". That is correctly reported as PERSON_NAME_CHANGED, not silently equal.
- TEXT_DIVERGENT on 1008 domains is English text differing between the two templates. Both have the same domain and question counts, so this is a template-version difference. It is plausibly not a defect.
- I also ran the reverse (source Mini, target Mbugwe): TEXT_DIVERGENT 1008, SOURCE_ONLY_WS 9817 (es 11872, fr 15983, zh-CN 8426 alternatives), PERSON_NAME_CHANGED 1. The 5 target-only persons are a stat (`target_only_not_stock 5`), not items. That follows the design: only a missing stock person is an item.
- In every case divergence was reported and never silently equal. The SOURCE_ONLY_WS counts are kept separate from TEXT_DIVERGENT.

Observation for QC: on Mbugwe vs Mini, 1008 TEXT_DIVERGENT domains is a large count. If the Mini-to-Target run shows en-text divergence, that is a real signal and not noise. Cycle 18 measured no shared-ws text difference between Mini and pristine Target.

## C. NOT VERIFIED

The Ejagham Mini to freshly restored Target end-to-end sweep needs a Target restore and write. It was not run. No claim is made about the `coverage.template_furniture` block from a real `project` artifact.

Correction to the programmer's command: `project` requires `--baseline-sha256` whenever `--backup` is given. Per `--help` and the check at `run_fullcopy_sweep.py:1999`, a missing hash is rejected. The backup's SHA-256 is `41bc18b3f1580f147d5788022d9e625068349f486cd0831eda038720f8bf0995`, taken with `sha256sum` on `backups/Target 2026-07-06 0218.fwbackup`.

Run later, when nothing else is using Target:

1. Restore first. `restore.py` has no CLI, only the function `restore_target(project_name, backup_path=None, projects_root=None)`:
   ```
   python -c "import sys; sys.path.insert(0,'.'); from tests.integration.harness.restore import restore_target; restore_target('Target', r'backups/Target 2026-07-06 0218.fwbackup')"
   ```
2. Then:
   ```
   python debug/run_fullcopy_sweep.py project --source "Ejagham Mini" --target Target --backup "backups/Target 2026-07-06 0218.fwbackup" --baseline-sha256 41bc18b3f1580f147d5788022d9e625068349f486cd0831eda038720f8bf0995 --intent baseline --exclude-categories "" --diagnostic-level normal
   ```
   - I did not verify whether `project` itself re-restores from `--backup` (`harness.restore_target` is referenced at line 1012), so the explicit restore in step 1 is the safe choice.
   - `--ws-mapping-mode` defaults to `full`; leave it.

Expected `coverage.template_furniture` in the artifact:
- CmDomainQ: status NATURAL_KEY_MEASURED, `comparisons_performed` about 1792, and no EXTRA/MISSING_QUESTION, ORDER_DIVERGENT or TEXT_DIVERGENT items. SOURCE_ONLY_WS items for fr, es and zh-CN across Question, ExampleWords and ExampleSentences. At minimum the Question counts are fr 7933, es 5929, zh-CN 4384, which is what Mini's source-only alternatives against an en-only Target would give. `source_only_ws_alternatives` is non-empty.
- CmPerson: NATURAL_KEY_MEASURED, 0 items. Both sides have the stock Default User GUID.
- `reports_clean` is False, because SOURCE_ONLY_WS lowers it by design. It is report-only and feeds no verdict.
- If instead the Target-side read errors, the class would show NOT-EVALUATED with a reason. That would be a finding.

## Residual notes for the lead and QC

- The editable install points at the main checkout. Any non-pytest invocation (for example `debug/run_fullcopy_sweep.py` imports of `gramtrans`) may load pre-T073 `census.py` unless `PYTHONPATH=src` is set. Check which tree the later live sweep imports from.
- `tests/integration/_snapshots` and the 038 live tests, which the programmer flagged as possibly needing a re-pin, were not run or assessed (integration-marked).

Report path: `specs/035-fullsweep-fidelity/reviews/cycle24-verification.md` (to be saved verbatim by the caller). Scratch outputs: `C:\Users\thoua\.paseo\worktrees\0xhkc4jv\t073-scratch\b_out.txt` and `a1.txt`.
