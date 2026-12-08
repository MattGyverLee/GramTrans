*Saved verbatim by the main session from lex-verification's returned report.*

# Cycle 20 live verification (Ejagham Mini -> Target), branch 035-engine-gap-ledger

**Verdict: the run reached a real verdict (UNEXPLAINED_LOSS), as declared. The cycle-19 crash is gone. One strict PASS criterion is not met: artifact status is "failed". Separately, the artifact lacks per-class OUT buckets and lost_ledger_eligible_by_field.**

Setup: worktree clean at HEAD 0f31696 (matches cycle20-programmer). flexicon imports from D:\Github\_Projects\_LEX\flexicon. FieldWorks was not running. Only Mini (read) and Target (write) were opened. No lock errors. Scratch dir S = ...\scratchpad\c20-live (artifact: `S/artifacts/Ejagham Mini.json`, logs: `S/cli.log`, `S/preflight.log`).

**(a)** The artifact has status "failed", reason "unresolved findings / idempotency divergence", errors [], and no HarnessError. phase_reached is restore_final, and all 7 phases completed. Verdict is UNEXPLAINED_LOSS. The artifact exit_code is 1 and the process exit code is 1, so they agree. Preflight reported MATCH, exit 0. "failed" is the status that accompanies an unresolved-findings verdict, not a crash. Judged against your literal "status not failed" criterion, though, it does not meet it. Please rule on that.

**(b) Guards**
- Pass (10): BASELINE-DELTA, COMPARISONS-PERFORMED, EMPTY-CORROBORATION, UNHANDLED-SUBTYPE, IDEMPOTENCY-IN-WRITTEN-CLASSES, ACCESSOR-INTEGRITY, HANDLE-INTEGRITY, NO-TRUNCATION, ARTIFACT-INTEGRITY, NO-ENGINE-BUG-AS-LOSS, CLEAN-CLOSE. That is 11 listed; none is not-evaluated.
- Fail (4), which drive the verdict:
  - CATEGORY-COVERAGE (FR-096): 12 enabled categories were never measured and not recorded as excluded. They include allomorph and custom_fields.
  - TOTAL-ACCOUNTING (FR-097): 13,054 source objects landed in no bucket; 0 allowlist overflows.
  - PLAN-CONSERVATION (FR-101): 7 category discrepancies; planned 329 vs. accounted fewer.
  - NO-EXTRA (FR-102): 206 newly-present objects trace to no source object.
- No guard is vacuous or not-evaluated.

**(c) OUT bucket per class: not obtainable from the artifact.** The artifact carries only the total, out_of_scope = 217, with no per-class split, and no findings row exists for any of the 16 classes. The reconcile did not crash on them (the cycle-19 CmCell crash is fixed). Counts from census_before, which equal census_after_second (present on both sides, none lost):

| Class | Objects |
|---|---|
| CmCell | 29 |
| CmFilter | 26 |
| CmOverlay | 1 |
| CmResource | 1 |
| CmRow | 30 |
| DsConstChart | 0 (absent) |
| DsDiscourseData | 1 |
| FsFeatureSystem | 2 |
| LangProject | 1 |
| LexDb | 1 |
| MoMorphData | 1 |
| PhPhonData | 1 |
| PhPhonemeSet | 1 |
| RnResearchNbk | 1 |
| StStyle | 54 |
| VirtualOrdering | 0 (absent) |

These sum to 150 of the 217 out_of_scope, so the other 67 belong to previously rostered classes. I have no sample detail strings, because none are emitted.

**(d) Bucket totals** (15,142 objects in total):

| Bucket | Count |
|---|---|
| transferred_equal_payload | 1,471 |
| already_present_equal_payload_verified | 400 |
| identity_substitution | 0 |
| dropped_allowlisted_within_cap | 0 |
| out_of_scope | 217 |
| ledger_explained_engine_gap | 0 |
| unaccounted | 13,054 |

Unaccounted attribution is confirmed in the findings rows. Verdict counts across 20,839 findings:
- absent-from-target-with-no-explanation: 10,158
- DISTORTED: 6,954
- present-but-payload-compared-unequal: 2,863
- LOST-BUT-ACCOUNTED: 827
- dropped-and-reported-with-no-allowlist-entry: 33 (29 alignment-token, 4 approve-downgraded)
- SILENTLY_UNSET: 4

**(e) lost_by_field:** it holds field names per class, with no counts. Counts therefore cannot be ranked. It has 28 classes and 63 class-field pairs. The first 10 pairs, in artifact order, with my attribution:
- CmAgent: Notes, OwnerPlacement. Notes is unattributed; OwnerPlacement is T072.
- CmFolder.OwnerPlacement: T072.
- CmPossibility: Abbreviation, Name, SubPossibilities. #305 is a likely cause for the multilingual Abbreviation and Name; SubPossibilities is unattributed.
- CmSemanticDomain: Abbreviation, Description, Name (#305 likely); OwnerPlacement (T072); Questions (unattributed).
- FsClosedFeature.CatalogSourceId, FsComplexFeature.CatalogSourceId, FsFeatStrucType.CatalogSourceId, FsSymFeatVal.CatalogSourceId: unattributed.
- FsFeatStrucType: Abbreviation, Name (#305 likely).
- LexEntry.CitationForm: unattributed.
- LexEntryInflType: Abbreviation, Description, GlossAppend, Name, ReverseAbbr, ReverseName (#305 likely), plus SubPossibilities (unattributed).
- ledger_covered_by_field is "unseeded".
- I found no #306 or T073 entry among the lost fields. custom_fields is among the 12 unmeasured categories.

**(f) `lost_ledger_eligible_by_field` is absent.** The artifact has `census.field_loss.ledger_covered_by_field` ("unseeded") and `lost_by_field` instead. The coverage block says field_loss is "not measured".

**(g) engine_gap_ledger:** entries 0; in_scope, matched, consumed, refusals, stale and issue_checks are all empty. field_plane.measured is true, mode full, 65 classes enumerated, 15,142 objects. cli.log has 0 `gh` calls.

**(h)** restore_evidence_final shows sha256 41bc18b3...0995 and an empty residue delta. I re-restored Target myself (11 files); the backup sha256 is 41bc18b3f1580f147d5788022d9e625068349f486cd0831eda038720f8bf0995. Target is at baseline.

**(i)** Worktree git status is empty. HEAD is 0f3169634c3b498b8e5f41f62071d3ae7507c239.

**Summary:** the expected UNEXPLAINED_LOSS was reached with no crash and with consistent exit codes. It is driven by 4 failed guards (CATEGORY-COVERAGE, TOTAL-ACCOUNTING, PLAN-CONSERVATION, NO-EXTRA), and no guard is not-evaluated. Two caveats stand. First, status is "failed". Second, the artifact does not report per-class OUT buckets or lost_ledger_eligible_by_field, so (c), (e) and (f) cannot be fully satisfied from this artifact. If you need them, the artifact schema may need extending.
