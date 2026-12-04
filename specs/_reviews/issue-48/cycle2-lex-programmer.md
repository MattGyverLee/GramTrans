# Issue #48 cycle 2 -- lex-programmer

## Site changed
- categories.py ~1764: IFsComplexFeatureFactory now `raise _create_guid_failure("IFsComplexFeatureFactory", src_guid, e, detail="(complex feature)") from e`. Control flow and _safe_add_to_owner untouched; the comment above it was already accurate.

## Multi-line sweep (regex across lines + grep for "not support"/"Create(Guid)")
| Line | Site | Disposition |
|---|---|---|
| ~1766 | IFsComplexFeatureFactory | converted (cycle 2) |
| ~1882 | IFsClosedFeatureFactory | converted (cycle 1) |
| ~1923 | IFsSymFeatValFactory | converted (cycle 1) |
| ~2502 | IMoInflClassFactory | converted (cycle 1) |
| ~3279 | IMoStemNameFactory | converted (cycle 1) |
| ~13333, ~14916 | _create_with_guid / _oa | converted (cycle 1) |
| 3728, 3903, 4061 | variant types / semantic domain | out of scope, left (P2 deferred); already say "failed", with repr |
| ~11505 | _create_entryref (returns None on any exception) | different shape (silent swallow, no message); left, flag for P2 |
No other hand-rolled "does not support" text remains.

## Tests added (tests/unit/test_issue48_create_guid_errors.py, each dup + api)
test_complex_feature_site, test_closed_feature_site, test_sym_feat_val_site, test_inflection_class_site, test_stem_name_site. All driven through the real *_execute_action entry points with a stubbed SIL.LCModel and fake handles; no site skipped. Dup case asserts the GUID, InvalidOperationException, no "does not support"; TypeError asserts "does not support Create(Guid)". Live: test_duplicate_guid_complex_feature_site.

## Unit results
- New file: 22 passed. With test_038_t121_phoneme_codes + test_038_process_rules: 110 passed.
- Full tests/unit: 4905 passed, 5 failed (all test_035_*, pre-existing), 81 skipped, 14 xfailed.

## Live gate
Restored Target from "Target 2026-07-06 0218.fwbackup" (and re-restored afterwards, by the fixture).
`FLEXLIBS_REQUIRE_LIVE=1 python -m pytest tests/integration/test_issue48_create_guid_live.py -v -s` -> 5 passed.
Note: Target has no feature defs, so the complex case collides with an existing phoneme GUID (identity map is cache-wide).
Messages:
- _create_with_guid: Factory IPhPhonemeFactory Create(Guid) failed for GUID d74f40f6-ea5e-11de-8028-0013722f8dec: System.InvalidOperationException: Can not create more than one object with identical GUIDs
- _create_with_guid_oa: Factory IPhSimpleContextNCFactory Create(Guid) failed for GUID d74f40f6-ea5e-11de-8028-0013722f8dec: System.InvalidOperationException: Can not create more than one object with identical GUIDs
- complex feature: Factory IFsComplexFeatureFactory Create(Guid) failed for GUID d74f40f6-ea5e-11de-8028-0013722f8dec: System.InvalidOperationException: Can not create more than one object with identical GUIDs
(Only project opened: Target. No commit, no push.)
