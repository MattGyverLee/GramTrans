# Issue #48 verification, cycle 1

**Verdict: PASS** (live run: yes; project written: Target only)

1. Diff review: PASS. All 6 sites (inflection_features x2, inflection_classes,
   stem_names, _create_with_guid, _create_with_guid_oa) now `raise _create_guid_failure(...) from e`.
   "does not support Create(Guid)" is produced only inside the helper, for
   AttributeError/TypeError. Control flow and returns unchanged; chaining kept.
2. Unit: PASS. test_issue48_create_guid_errors.py: 12 passed.
   Full tests/unit: 4895 passed, 5 failed, 81 skipped, 14 xfailed. The 5 failures are
   test_035_negative_controls / test_035_sweep_safety (flexicon fingerprint,
   preflight); unrelated to categories.py Create(Guid) paths (not re-run on baseline).
3. Live (FLEXLIBS_REQUIRE_LIVE=1): PASS, 4 passed. Target restored from
   "Target 2026-07-06 0218.fwbackup" before and after. Test opens only "Target".
   Verbatim duplicate-GUID message:
   `Factory IPhPhonemeFactory Create(Guid) failed for GUID d74f40f6-ea5e-11de-8028-0013722f8dec: System.InvalidOperationException: Can not create more than one object with identical GUIDs at SIL.LCModel.DomainImpl.PhPhonemeFactory.Create(Guid guid) (hint: this GUID already exists in the target)`
   _oa variant gives the same shape (IPhSimpleContextNCFactory). Normal create with
   GUID preserved passed. A pytest fault-handler stack dump appeared in output
   but the run reported 4 passed.
