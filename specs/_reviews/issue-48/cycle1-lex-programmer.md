# Issue 48 -- cycle 1 -- lex-programmer report

## Edited sites (src/gramtrans/Lib/categories.py)
- New helper `_create_guid_failure(factory_name, guid_str, exc, detail="")` at line 13240 (returns a RuntimeError, never raises).
  AttributeError/TypeError -> "Factory X does not support Create(Guid); cannot align GUID G <detail>".
  Anything else -> "Factory X Create(Guid) failed for GUID G: <exc.GetType().FullName or type name>: <text>" plus
  "(hint: this GUID already exists in the target)" when the text says identical/duplicate GUID.
- Call sites (all `raise _create_guid_failure(...) from e`): IFsClosedFeatureFactory 1882 (detail keeps the
  "duplicate feature on re-run" note), IFsSymFeatValFactory 1923 (detail "(value GUID on feature F)"; the message now
  names the value GUID as the GUID), IMoInflClassFactory 2502, IMoStemNameFactory 3279, _create_with_guid 13333,
  _create_with_guid_oa 14916.
- Docstrings updated: _create_with_guid (~13300), _create_with_guid_oa (~14905).
- Grep confirms no other "does not support Create(Guid)" sites remain in src.
- Control flow, Add-to-owner handling, _safe_add_to_owner and return values unchanged.

## git diff --stat (my files)
src/gramtrans/Lib/categories.py | 84 +++++++++++++++++++++++++++++------------ (59 +, 25 -)
New (untracked): tests/unit/test_issue48_create_guid_errors.py, tests/integration/test_issue48_create_guid_live.py,
reviews/issue-48/cycle1-lex-programmer.md

## Unit tests
- New file + test_038_t121_phoneme_codes.py + test_038_process_rules.py: 100 passed.
- Full tests/unit: 4878 passed, 5 failed, 81 skipped, 14 xfailed.
  The 5 failures are unrelated flexicon-capability-fingerprint drift (spec 035; OpenProject gained
  progress/strict_transactions params): test_035_negative_controls::..._only_admissible_demonstration and four in
  test_035_sweep_safety.py. They do not touch Create(Guid) messages. I did not run them against a clean HEAD
  (stash was forbidden), so "pre-existing" is inferred from the failure text, not proven.
- The unit tests inject a stub `System.Guid` via sys.modules (pythonnet is not loaded in unit runs).

## Live gate
Command: `FLEXLIBS_REQUIRE_LIVE=1 python -m pytest tests/integration/test_issue48_create_guid_live.py -v -s`
Result: 4 passed. Target restored from backups/"Target 2026-07-06 0218.fwbackup" before and after; only "Target" opened.
Verbatim duplicate messages:
- `Factory IPhPhonemeFactory Create(Guid) failed for GUID d74f40f6-ea5e-11de-8028-0013722f8dec: System.InvalidOperationException: Can not create more than one object with identical GUIDs\n   at SIL.LCModel.DomainImpl.PhPhonemeFactory.Create(Guid guid) (hint: this GUID already exists in the target)`
- `Factory IPhSimpleContextNCFactory Create(Guid) failed for GUID d74f40f6-ea5e-11de-8028-0013722f8dec: System.InvalidOperationException: Can not create more than one object with identical GUIDs\n   at SIL.LCModel.DomainImpl.PhSimpleContextNCFactory.Create(Guid guid) (hint: this GUID already exists in the target)`
Normal path: _create_with_guid and _create_with_guid_oa with a fresh uuid4 both succeeded and the new object's Guid matched.

## Deviations / notes
- The live fixture opens Target with `undoable=False` (as production api.py does); the default open has no ambient task
  and Create(Guid) failed with "Not in the right state to register a change" on the normal path.
- Close is `CloseProject()` (may save); Target is re-restored afterwards, so nothing persists.
- The .NET message includes a stack-trace line ("at SIL.LCModel...") because str(exc) does; left as is.
- Not committed or pushed, per instructions.
