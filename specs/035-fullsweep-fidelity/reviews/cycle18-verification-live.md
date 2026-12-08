*Saved verbatim by the main session from lex-verification's returned report.*

# Cycle 18 -- lex-verification: live empty-ledger regression (Ejagham Mini -> Target)

**Summary:** A/B is IDENTICAL (7785 findings, 66 distinct (class,field,kind,subtype) keys, 0 diffs, 0 LedgerExplained). The real CLI path did NOT reach a verdict: preflight MATCH (exit 0), but the `project` run crashed in reconcile with an R7 OutOfScopeClassError (CmAgentEvaluation), artifact verdict VACUOUS / exit_code 4, process exit 1. Pristine: CmPerson = 1 and identical on both projects. CmDomainQ = 7938 on both, but Target's copies carry en only (fr/es/zh-CN are absent) and have different GUIDs from Mini's.

**Setup.**
- No FieldWorks.exe was running at any point (checked before each write).
- Only Ejagham Mini (read-only) and Target (written) were opened.
- flexicon imported from `D:\Github\_Projects\_LEX\flexicon\flexicon\__init__.py`.
- Scratch is `...\scratchpad\c18` (scripts `restore.py`, `read.py`, `xfer.py`, `meas.py`; logs `cli.log`, `A.log`, `B.log`; `A.json`, `B.json`).

**Step 1.** Headless restore of Target from the 2026-07-06 0218 backup succeeded (11 files).

**Step 2: pristine readings (Mini vs restored Target).**

| Item | Mini | Target |
|---|---|---|
| CmPerson | 1: 5d543e4f-50d7-41fe-93a7-cf851c1d229e, Name {en: "Default User"} | the same GUID and name |
| CmDomainQ total | 7938 | 7938 |
| CmSemanticDomain total | 1792 | 1792 |
| Domains that own questions | 1785 | 1785 |
| Per-domain question counts | identical distribution | identical distribution |
| WS on question text | en 7938, fr 7933, es 5929, zh-CN 4384 | en 7938 only |

- Domains whose ordered question text is identical between Mini and Target: 7 of 1792. Those 7 are the domains with no questions.
- Domains that differ: 1785 of 1792. Every one has the same question count, but the Mini side carries extra WS alternatives (fr only-mini 7933, es 5929, zh-CN 4384). I found no case where the text itself differed on a shared WS.
- The ordered CmDomainQ GUID lists also differ in 1785 domains (identical in only the 7 empty ones). Target's questions are therefore different objects from Mini's, not the same GUIDs.
- Samples:
  - 00041516-72d1-4e56-9ed8-fe235a9b1a68 (4 questions): Mini Q1 has en, es and fr; Target Q1 has en only.
  - 00269021-e1c4-474d-9dba-341d296bdac7 (12 questions): Mini has en and fr; Target has en.
  - 00364f0c-9a3a-4910-a82e-1ffbc4d4137f (15 questions): Mini has en, es and fr; Target has en.

**Step 3: real CLI path.**
- I added `--baseline-sha256 41bc18b3f1580f147d5788022d9e625068349f486cd0831eda038720f8bf0995`. The parser requires it with `--backup` (FR-170, lines 1886-1887). `--intent baseline` and `--exclude-categories ""` are valid; I changed nothing else.
- The preflight command was run without `--artifacts-dir`. It wrote `scratchpad/035_sweep/artifacts/preflight.json` inside the worktree. That path is gitignored, so `git status` is clean.
- The run completed first_transfer, census_after_first, second_transfer and census_after_second, then crashed. BASELINE-DELTA passed (2695 new objects).
- The crash is `OutOfScopeClassError: [R7] class 'CmAgentEvaluation' ... not in the coverage floor's in-scope roster`. The call path is `reconcile_project_objects` -> `reconcile_objects` (compare.py:309) -> `payload_equal` -> `_require_in_scope` (fieldplane.py:879).
- Artifact fields: `status: failed`, `phase_reached: restore_final`. The run's own restore_final put Target back to baseline.
- Ledger block: `{entries: 0, in_scope: [], matched: {}, consumed: {}, refusals: [], stale: [], issue_checks: [], invalidations: []}`. Empty and unseeded, 0 consumed.
- No `gh` call appears in the log.
- This is a crash in the harness, not a safety-gate refusal. It looks like a real defect on the branch: `reconcile_objects` hands an OUT class to `payload_equal`. I did not check whether main has the same defect.

Because the CLI crashed, I did the fallback: fresh restore, then `run_full_transfer("Ejagham Mini","Target",..., exclude=frozenset(), ws_mapping_mode="full")`.
- It ran in 67 s with rc 0.
- Adds: PHONEMES 11, NATURAL_CLASSES 3, PH_ENVIRONMENT 4, GRAM_CATEGORIES 15, INFLECTION_FEATURES 5, CUSTOM_FIELDS 2, FEATURE_STRUCT_TYPES 3, VARIANT_TYPES 5, AFFIXES 88, SLOTS 9, AFFIX_TEMPLATES 7, STEMS 164, TEXTS 9. These match cycle 15.
- `deferred_link_failures` has 1 entry.

**Step 4: A/B on the same Target state, separate processes, no re-transfer.**
- `build_field_plane` was called with its own in-scope classes. `drops=()`; pairing is by GUID-equal `payload_equal`, as in the cycle 15 pilot.
- Pass A imported `debug.fullsweep` and `src` from the main checkout. Pass B imported both from the worktree.

| Measure | A (main) | B (worktree) |
|---|---|---|
| Findings | 7785 | 7785 |
| Distinct (class,field,kind,subtype) keys | 66 | 66 |
| Key-by-key count diff | none | none |
| Pairs | 4734 | 4734 |
| Unmatched source objects | 10191 | 10191 |
| Comparisons performed / refused | 64937 / 11201 | 64937 / 11201 |
| Objects with findings | 2863 | 2863 |
| LedgerExplained values returned | 0 | 0 |
| Sample findings | identical | identical |
| field_reads (source / target) | 197261 / 167575 | 197261 / 167575 |

- The totals match cycle 15 exactly (7785 findings, 4734 pairs).
- The `ledger_explained_engine_gap` accounting bucket lives only in `reconcile_objects`, and my driver does not call that function. It is assigned only when `payload_equal` returns a LedgerExplained value, and that count was 0 on B, so the bucket is necessarily 0. I did not measure the bucket directly. The CLI path that would have measured it is the one that crashed.

**Acceptance:** A/B identical: met. No LedgerExplained: met. Bucket = 0: inferred, not directly observed. CLI verdict: not met, because it never produced a real verdict (the crash above), so UNEXPLAINED_LOSS was not observed.

**Final Target state:** restored from the backup, then given the full Mini transfer once (single pass, no second transfer). It is the transferred state that both A/B passes measured. It has not been restored since, and FieldWorks was never opened on it. No repo files were modified.
