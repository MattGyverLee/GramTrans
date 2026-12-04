# Cycle 1 -- lex-qc -- issue #48

(lex-qc has no Write tool; the main session saved its returned report verbatim.)

Score: 78/100 -- FIX ISSUES. One Create(Guid) site was missed (P1); everything else checks out.

## P0
- None.

## P1
- categories.py:1766-1771: the IFsComplexFeatureFactory site still wraps every exception as "does not support Create(Guid)". A duplicate GUID there reproduces the #48 misreport, and the programmer's "no other sites remain" claim is false. Route it through `_create_guid_failure("IFsComplexFeatureFactory", src_guid, e)` and keep `from e`.
- The unit tests only exercise `_create_with_guid`, `_create_with_guid_oa` and the helper. The four hand-rolled sites (1882, 1923, 2502, 3279) have no regression test, so the sweep isn't locked in.

## P2
- categories.py:3728, 3903 and 4061 raise "Create(Guid) failed ... {e!r}" with no "does not support" wording. They are not misclassified, but they use a different format from the helper.
- categories.py:13262 uses a broad `except Exception` around `GetType().FullName`. It is safe and falls back to the Python type name, so this is acceptable.
- The .NET message includes a stack-trace line in the live output. The programmer noted this and it is cosmetic.

## Checks
- (a) Classification is correct. pythonnet raises TypeError for "No method matches given arguments" and AttributeError for a missing method. A .NET InvalidOperationException is neither, so it goes to the real-failure branch. `getattr(exc, "GetType", None)`, `callable` and `try` make the .NET type name safe for plain Python exceptions.
- (b) Swept: `_create_with_guid`, `_create_with_guid_oa`, IFsClosedFeatureFactory, IFsSymFeatValFactory, IMoInflClassFactory and IMoStemNameFactory. Missed: the complex-feature site (P1).
- (c) `from e` is kept at every converted site, and the `detail` text is preserved on both branches.
- (d) The messages are ASCII only and the docstrings are accurate.
- (e) The unit tests would fail on the old code, because the duplicate-GUID cases assert "does not support" is absent. The live test skips at module level unless `FLEXLIBS_REQUIRE_LIVE=1`, fails instead of skipping once it is set, and opens only Target. It restores Target before and after, and the 4 live passes show the real duplicate-GUID message. It checks for the error text, not field values, which is acceptable for an error-path fix.

## Gates
- Pattern audit: the sweep missed a sibling (the P1 above).
- Live evidence: present in the programmer's report. There is no `specs/<feature>/evidence` artifact, which was not checked.
