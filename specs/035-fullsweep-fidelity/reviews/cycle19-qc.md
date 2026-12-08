*Saved verbatim by the main session from lex-qc's returned report.*

# Cycle 19 -- lex-qc delta review: T045g fix round (branch head b1e6545)

Cycle 19 QC delta: Score 92/100, APPROVE-MERGE. No new P0 or P1. This is a static review. I did not run tests, did not re-verify the negative-controls.json hashes, and did not re-check the red/green claim that the driver test fails on f1c02d6.

(1) P0 reconcile fix: closed.
- The change is driver wiring only: out_of_scope_predicate at run_fullcopy_sweep.py:503-535, forwarded through reconcile_project_objects at :549-565, and wired at the call site at :1270.
- The predicate uses floor.in_scope_classes, the same set that _require_in_scope checks, so the two cannot disagree.
- _require_in_scope is untouched. test_field_plane_guard_is_not_relaxed (c19 test:249) pins the refusal.
- An OUT object cannot be silently dropped. compare.py:283-295 assigns it BUCKET_OUT_OF_SCOPE with a detail string, before identity resolution. The detail says "listed, not compared (floor list: X)" plus present or absent in the target. Test :167 asserts total == 2, and :181 calls assert_exactly_one_bucket_each.
- An unrostered class cannot reach out_of_scope. The predicate raises HarnessError for any class on no floor list (:528-533).
- Drop guards: consumed_drops is write-only, and the test at :198 shows a drop on an OUT item changes neither counts nor guard results. Good enough.

(2) P1(b): closed. lost_by_field is now unfiltered (census.py:486-488). A separate lost_ledger_eligible_by_field key is added (:489-491). The driver test at c19:343-346 pins both keys.

(3) Driver tests: genuinely end to end.
- Dropping the out_of_scope forward: test :167 fails with OutOfScopeClassError, since it runs the real run_one_project with no new kwargs.
- Dropping ledger_matcher.any_consumed() (run_fullcopy_sweep.py:1433): the consumed run would give CLEAN_PASS, so the PASS_WITH_ALLOWLIST assertion at :334 fails.
- Item (ii) from the main session: forcing the other guards is acceptable. The _consumed expression, finalize_verdict, the comparator and the artifact block are all real, and TOTAL-ACCOUNTING stays real. The tests would fail on the wiring drift they target. The fake guards only remove noise.
- Residual gap: forced guards mean an interaction bug in another guard is not covered here. That is a P2 and out of scope for this item.

(4) P2(c) is kept and documented, and the test at :383 shows all 15 guards plus the loss still published. P2(d) is done: the "stale: not evaluated" label is tested at :349 and :408, and the plain "stale" label at :370. The docstrings in ledger.py, verdict.py, census.py and fieldplane.py are updated as ruled.

(5) Docs: they match the code. verdict-exit-model.md:38 and :161, and quickstart.md:104-106 and :134, agree with the code and the tests. I found no invented triggers.

Item (i): a hard HarnessError for an unrostered class is the right fail-loud behaviour, since nothing reads the CONTRADICTION_CLASS_NOT_ON_FLOOR contradiction into a verdict. Bucketing the class would pass it silently. test_unrostered_contradiction_alone_does_not_reach_a_verdict (:226) pins this with a grep on verdict.py, guards.py and artifact.py. The cost is that the raise is mid-walk and nothing in run_fullcopy_sweep.py catches HarnessError, so a real sweep yields no artifact for that project. That is acceptable for a roster defect.

P2 follow-ups (non-blocking):
- Document the unrostered-class raise in the quickstart troubleshooting section.
- The grep-pin test is brittle if "reports_clean" later legitimately appears in those modules.
- Cherry-pick to main needs negative-controls.json re-recorded, as the programmer noted.
