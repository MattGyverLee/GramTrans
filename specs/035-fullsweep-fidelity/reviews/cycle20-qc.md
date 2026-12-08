*Saved verbatim by the main session from lex-qc's returned report.*

# Cycle 20 -- lex-qc delta: coverage-floor roster of 45 classes

QC cycle 20 (static): 90/100, **APPROVE-MERGE** (no P0/P1).

(1) Floor reasons: all 45 match the ruling. FsOpenFeature (coverage-floor.json:222) and VirtualOrdering (:410) carry the ruling's UNMEASURED CANDIDATE wording verbatim, and neither is called furniture. StStyle (:406) and CmBaseAnnotation (:118) correctly use the user-decision wording, with no furniture claim. Discourse charts (DsConstChart, ConstChart*) stay out of scope, as ruled. No reason says "lossless" or "clean". Test `test_unmeasured_candidates_are_never_worded_as_furniture` guards the four candidates.

(2) Up-front check: run_fullcopy_sweep.py:1168-1185 runs after the source fingerprint and before `restore_from_pinned_baseline` (:1192). It names every unlisted class with its count in one [R7] error, refuses a missing source, and writes the artifact (status failed, phase setup) and flushes it before re-raising. The test asserts `writes == []`. The reconcile predicate (:503-543) never buckets an unlisted class: it collects, labels "UNLISTED", and `.check()` (:1326) raises. It stays fail-loud.

(3) Tests: the corpus roster test (t045h:266) reads the committed JSON and is meaningful. The Mini-65 driver test (c19:452) goes through the real `run_one_project` with the committed Mini counts, but the scan and census edges are faked. Drive coverage is fine for the roster claim.

(4) Scan JSON: the keys are sorted, and the scan sorts projects, skipped and missing. But `generated_at` changes on every run, so the file is not byte-reproducible. It is also tied to the local 197-project root. Reproducible in method, not in bytes.

(5) Quickstart entry (quickstart.md:167-193): accurate against the code (message text, check ordering, artifact fields, regenerate command, floor list name).

P2 list:
- survey_class_presence.py:52 -- `generated_at` makes diffs noisy. Add a `--check` mode or a note that only the counts are normative.
- coverage-floor.json:151 -- CmMediaURI says "Confirm whether the CmFile and media spec covers them (see Unsure)". This is an open question and a dangling reference to a ruling doc, not a reason. Resolve it or reword.
- coverage-floor.json:123-131 (CmRow, CmCell, CmFilter) and :118 -- the ruling's "Unsure" items (CmFilter ownership of rows and cells) are asserted as fact and not verified. Add a note, or verify via `Owner.ClassName`.
- Floor reasons cite "Follow-up D1" to "D4". Cite the issue numbers instead (#309 FsOpenFeature, #310 VirtualOrdering, #311 StStyle, #312 CmBaseAnnotation) so the reasons are traceable. Update quickstart step 2 to match.
- run_fullcopy_sweep.py:1178-1185 -- the failure path sets status and reason but not `verdict` or `exit_code`, unlike the ALLOWLIST_INVALID path at :1133. Make it consistent.
- The Mini test (c19:468) asserts only that there is no HarnessError. Also assert the verdict or status.
- `unlisted_source_classes` (:562) treats a known_absent class with count above 0 as unlisted. That is arguably right. Add a comment saying so.
