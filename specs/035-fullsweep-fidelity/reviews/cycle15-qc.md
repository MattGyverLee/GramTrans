*Saved verbatim by the main session from lex-qc's returned report.*

# Cycle 15 -- lex-qc: T045i re-review

**Score: 93/100. Decision: APPROVE.** I read code and tests only. I did not run the suite and did no live-LCM work. I did not re-run Mutation B or the Mini gather; I rely on the cycle-14 report for both. Branch head per the report is 6e91bcc. No `src/` is touched. Pattern-audit gate: N/A (debug tooling, not a bugfix). Live-evidence gate: N/A (read-only tooling, no Operations or write path).

## P0
None.

## P1
None.

## P2
1. `debug/fullsweep/fieldplane.py:1286`: `wanted = present & set(classes)`. An IN class absent from a project's enumeration is never read and gets no unreadable record. This is pre-existing and is not an OUT-guard defect. Confirm that coverage reports such a class as "not measured", not "compared".
2. The roster entry `StTxtPara.ParseIsCurrent` still says `"fr": "FR-061"`. The test map now says FR-053. This is a contract edit and was flagged to the lead. Close it.
3. `field_reader.py:327-329`: a typed-GUID failure on tpt 6 falls back to the plain, decodable value. That is correct because it is only reached when decoding succeeded. The one-link-one-rendering claim then rests on `GetGuidFromProps` succeeding consistently. Consider a test of the fallback branch.
4. The cycle-13 P2s remain, pre-existing and unchanged: `fieldplane.py:1188` and `1198` swallow object-identity and owner errors in `_enumerate_objects`. Integer and Time fields are refused as "not compared". `field_dispatch.py` is kept, with its removal ticketed in tasks.md.

## Verification
**(a) P1-1 and P1-2: closed durably.**
- P1-1: the caveat is in the `field_reader.py:77-92` docstring. It names the singleton, atomic-owning-chain and natural-key false positives. tasks.md:1709 carries a T035 PREREQUISITE (on main, 60bb7ba) that bars counting an owner-GUID finding as loss until an identity-aware rule lands. It sits in the spec, not only in a report.
- P1-2: this is enforced in code, not only commented. `ws_mapping_is_identity` and `inline_ws_ok` (`fieldplane.py:285`, `819-820`) refuse text and multistring values carrying inline `ws=` or `baseWs=` (`:631-634`) under any non-full or non-identity mapping. The refusal is counted in `refusal_reasons` as `NOT_COMPARED_INLINE_WS`, and `payload_equal` returns None, so it is not a silent pass. The ws caveat comments are in `ts_to_value` and `_props_items`.

**(b) Scoping: OK.**
- `run_fullcopy_sweep.py:565-568` and `824` pass `classes=floor.in_scope_classes` to the gathers, and `:608` passes `in_scope_classes` to the comparator.
- `OutOfScopeClassError` (`fieldplane.py:763`) is raised both at construction (`:861-863`) and via `_require_in_scope`. It names the class and R7.
- The guard only raises for classes outside the in-scope set. Narrowing is `present & in_scope`, so an IN class is never dropped by it (see P2-1).
- OUT classes keep the hard-coded "listed, not compared" claim. The cycle14_scope tests pin the `classes=` argument, check that `Note` is never read, and check the claim wording.

**(c) CmCell: OK.**
- The fix is a pre-check, not a skip. `lcm_str_prop` (`field_reader.py:292-340`) goes through reflection, and the decode failure becomes a catchable `UnicodeDecodeError`.
- tpt 6 is rendered as `odt<N>:<guid>`. Any other undecodable property raises `FieldReaderError` with "Refusing to skip it".
- The reader never calls the crashing direct call; a test uses a BaseException-raising fake to pin this.
- The per-class catch (`fieldplane.py:1302`) records `unreadable_classes` with the exception text. A class that fails cannot read as clean.

**(d) Controls: OK.**
- `_ControlCensus` carries `coverage.field_types` (`guards.py:1422-1438`), so the controls go through the typed path.
- A spy test asserts no `compare_field` call has `field_type=None`.
- `verdict_produced` is now observed (`:1534`, `1598`), and `verdict_expected` is kept next to it.
- The Mutation B result is credible: before, one staleness test failed; now four tests fail, including the seeded-defect test for the link control.

**(e) Assertions: none weakened.** The only change is the FR label in the `test_035_compare.py:62-64` map, with an explanatory note. Every new test adds pins. The unrelated stale-lock test failure was fixed by deleting the dead `_open_readonly` together with the dead probe body.

**(f) Broad excepts: none new that swallow.** The new `lcm_str_prop` excepts are specific (`UnicodeDecodeError`) or re-raise as `FieldReaderError`. The one `except Exception` at `field_reader.py:327` either raises or falls back only on a successfully decoded value (P2-3). The excepts in `run_fullcopy_sweep.py` record the exception with `traceback.format_exc()`.

**Suite:** the 3 integration failures are identical on branch and main, and CI deselects them via `-m "not integration"`. The draft issue is the right follow-up; it is not filed.

Reviewed: `D:/Github/_Projects/_LEX/GramTrans-035-engine-gap-ledger/debug/fullsweep/field_reader.py`, `fieldplane.py`, `guards.py`, `debug/run_fullcopy_sweep.py`, `tests/unit/test_035_t045i_cycle14_scope.py`, `test_035_compare.py`, and `D:/Github/_Projects/_LEX/GramTrans/specs/035-fullsweep-fidelity/tasks.md`.
