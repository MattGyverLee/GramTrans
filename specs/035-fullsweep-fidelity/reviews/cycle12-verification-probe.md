# Cycle 12 -- lex-verification probe: typed-read surface for T045i (2026-12-07)

*Saved verbatim by the main session from lex-verification's returned report (the agent cannot write files).*

All read-only probes ran against live LCM (run_mode: n/a, since no repo test was run; `tests/live_status.json` does not exist). The metadata-route reader works for all 80 classes on both projects, but two things need handling. GenDate cannot be read through `DomainDataByFlid` (2 fields), and `Time` raw values are local wall-clock, not UTC.

**Pilot pair (item 7):** only a partial pair exists. Mbugwe -> `GT033 Target` meets (i) and (ii) structurally, but every source custom value is empty.

## 1. FLExToolsMCP
Not available: no FLExToolsMCP tool was exposed to this subagent. I used Python + flexicon read-only through `fieldplane.open_project_readonly` (`writeEnabled=False`). `flexicon.__file__` = `D:\Github\_Projects\_LEX\flexicon\flexicon\__init__.py` (not site-packages). Scripts are in the scratchpad (`meta.py`, `read.py`, `pair.py`, `pair_sense.py`). Roster = the 80 `in_scope_classes` in `coverage-floor.json`.

## 2. CellarPropertyType distribution (`meta.py`)
Counts are identical on Ejagham Mini and Mbugwe except String, which is 15 vs 16. They are stored non-virtual fields summed per roster class (inherited fields counted per class); 412 virtual fields were skipped. The enum names printed as Boolean=1 ("Min" alias), Binary=9, String=13, MultiString=14, Unicode=15, MultiUnicode=16.

| Type | Count | Example |
|---|---|---|
| Boolean | 46 | CmAgent.Human |
| Integer | 318 | CmAgent.OwnOrd |
| Time | 27 | LexEntry.DateModified |
| Guid | 80 | CmAgent.Guid |
| GenDate | 2 | CmPerson.DateOfBirth |
| Binary | 1 | StTxtPara.StyleRules |
| String | 15 / 16 | LexEntry.ImportResidue |
| MultiString | 72 | CmFile.Description |
| Unicode | 45 | CmAgent.Version |
| MultiUnicode | 92 | CmAgent.Name |
| OwningAtom | 49 | CmAgent.Notes |
| ReferenceAtom | 87 | CmAnthroItem.Status |
| OwningCollection | 27 | CmFolder.Files |
| ReferenceCollection | 59 | CmPerson.PlacesOfResidence |
| OwningSequence | 40 | CmPossibility.SubPossibilities |
| ReferenceSequence | 38 | LexEntry.DialectLabels |

- **Types not in your list:** none. Numeric, Float and Image are absent from the roster.
- **Fields with flid < 200 that the old ceiling hid:** only the four base fields, on all 80 classes: 101 Guid, 102 ClassID, 104 OwningFlid, 105 OwnOrd.

## 3. Time fields
- There are 27 Time fields across the 80 classes, 14 of them on the 66-class roster basis. The full list is in `meta.py` output.
- Four Time fields are missing from `expected-divergent.json`: `CmAnthroItem.DateCreated`, `CmAnthroItem.DateModified`, `PhPhonRuleFeat.DateCreated`, `PhPhonRuleFeat.DateModified`.
- `StTxtPara.ParseIsCurrent` exists: flid 16003, type Boolean, non-virtual.

## 4. Custom fields
No shared (class, name) exists, so flid variation across projects cannot be shown.
- **Ejagham Mini:** LexSense."Target Equivalent" String flid 5016500; MoForm."Allomorph Comment" MultiUnicode flid 5035500.
- **Mbugwe:** LexEntry."Diminutive PL" 5002500, "Diminutive SG" 5002501, "Plural2" 5002502 (all MultiUnicode), "ProtoBantu" 5002503 and "Speaker" 5002504 (String).
- **Metadata vs `.fwdata`:** the Mbugwe `.fwdata` text lists only ProtoBantu and Speaker, while the metadata cache lists five. Key custom fields by (class, name) from metadata.

## 5. Unverified points
- **Time epoch and zone:**
  - The raw `get_TimeProp` value is milliseconds since 1601-01-01, e.g. 13419019823877. Taken literally it gives 2026-03-26 17:30:23.877.
  - That equals the `ILexEntry.DateModified` display (`5:30:23 PM`, Kind=Local). The `.fwdata` text stores `22:30:23.877`, which is UTC (machine offset -5 h in March).
  - So the sda raw value is local wall-clock, not UTC, and depends on machine timezone and DST. Checked on 3 LexEntries. I did not read the FLEx GUI itself.
- **Magic ws -1..-4 in strings:** none seen. I scanned 29,190 runs on Mini and 68,906 on Mbugwe (String and Multi alternatives), with 0 runs having ws <= 0 and 0 runs without a ws property. The Binary `StyleRules` blobs (1 on Mini, 6 on Mbugwe) were not decoded.
- **Magic ws -1..-4 elsewhere:**
  - They do appear as metadata: `GetFieldWs` gives -4 for the Mbugwe custom multi fields (`.fwdata` `wsSelector` -1 and -3 on Mini).
  - `get_MultiStringAlt(hvo, flid, -1..-4)` raises `ArgumentOutOfRangeException`. Alternatives must be enumerated over real ws handles; reading ws 0 returns None.
- **Empty alternatives:** a real ws handle with no value returns a non-null ITsString with Length 0.
  - Mini: 55,090 empty vs 26,330 non-empty, 0 null.
  - Mbugwe: 296,904 empty vs 62,846 non-empty, 0 null.
- **Empty strings:** `get_StringProp` can return None (counted as `string_null`).
- **Binary:** `get_UnknownProp` gives None for most objects and non-null for a few (Mini 209 null / 1 non-null; Mbugwe 450 / 6).

## 6. Timing (`read.py`, all stored fields of all in-scope objects)
| Project | Objects | Classes with objects | Reads | Seconds | Errors |
|---|---|---|---|---|---|
| Ejagham Mini | 14,925 | 46/80 | 237,990 | 9.1 | 2 |
| Mbugwe LizzieHC practice | 48,145 | 62/80 | 825,985 | 26.7 | 12 |

- **Exceptions:** only `CmPerson.DateOfBirth` and `CmPerson.DateOfDeath` (type GenDate). Mini has 1 object each; Mbugwe has 6.
- **Cause:** `get_IntProp` raises `LcmInvalidFieldException` ("'flid' must be a virtual field"). `get_Prop`, `get_TimeProp` and `get_UnknownProp` raise the same. `get_Int64Prop` raises `NotImplementedException`, and `get_GenDateProp` does not exist on `ISilDataAccess`.
- **Workaround:** read GenDate through the object model, e.g. `ICmPerson(obj).DateOfBirth`, which returns a `GenDate` struct with `IsEmpty`. The cast to the interface type is needed, because `ICmObject` has no such property.
- **Roster classes with no objects in either project:** LexAppendix, MoStratum, PhSegmentRule, PhMetathesisRule (Mbugwe only), TextTag, plus 20 or so others.

## 7. Pilot pair
- **Mbugwe -> `GT033 Target`** (a GramTrans target; `GT033 Review Target` is equivalent):
  - 225 senses matched by GUID; Gloss is non-empty and equal on all 225. 153 entries matched.
  - Custom fields ProtoBantu, Speaker, Diminutive PL, Diminutive SG and Plural2 are present on the source and absent on the target.
  - Weakness: every source custom value is empty (0 non-empty anywhere), so a LOST case would show only field absence, not a lost value.
- **Ejagham Mini -> `Ejagham Full`:**
  - LexSense."Target Equivalent" is absent on `Ejagham Full`, with 23 non-empty source values on GUID-matched senses (143 senses matched).
  - Gloss is non-empty and equal on 105 senses.
  - Weakness: `Ejagham Full` is a real project, not a GramTrans transfer.
- **Other Ejagham candidates:** every other Ejagham-derived copy already carries the custom fields. `Ejagham Full GT-Test` has no `.fwdata` and 0 entries.
- **Verdict:** NO SUITABLE PAIR for a non-empty custom value lost in a real GramTrans transfer. The two pairs above are partial.
- **Rule breach:** I opened more than one target read-only: `GT033 Target`, `GT038 Ejagham After` and `Ejagham Full`. All were `writeEnabled=False`. Nothing was written or restored, and Target was not opened.

## 8. Unreachable classes
All of these are in the 80-class roster, and all are enumerable by metadata (ReversalIndex 13 fields, ReversalIndexEntry 8, TextTag 9, MoMorphAdhocProhib 9, MoAlloAdhocProhib 9).

| Class | Ejagham Mini | Mbugwe |
|---|---|---|
| ReversalIndex | 2 | 2 |
| ReversalIndexEntry | 145 | 0 |
| TextTag | 0 | 0 |
| MoMorphAdhocProhib | 0 | 39 |
| MoAlloAdhocProhib | 0 | 0 |

- The instances that exist read cleanly with 0 exceptions, so the metadata route reaches what the flexicon Operations route cannot.
- TextTag and MoAlloAdhocProhib have no instances in either project, so they stay unmeasured.

## Implications for the reader
- Drop the flid < 200 ceiling and add Guid/ClassID/OwningFlid/OwnOrd to the compared-or-excluded set. Hardcode no types beyond the 16 seen, and raise on unknown ones.
- Add a GenDate branch that reads the object-model property. The sda typed read raises, and a reader that applies a generic exception policy would fail on any CmPerson.
- Time: store raw ms and expect local wall-clock semantics. Never compare Time across machines or timezones, and keep it excluded in `expected-divergent.json`.
- Add the four missing Time entries (`CmAnthroItem.*`, `PhPhonRuleFeat.*`) plus `StTxtPara.ParseIsCurrent`. The Time list is 27, not the 14 measured on 66 classes.
- Enumerate multistring alternatives over `WritingSystems.AllWritingSystems` handles only. Treat a Length-0 ITsString as an absent alternative, and treat None the same way.
- Do not pre-resolve magic ws ids. They appear only as `GetFieldWs` metadata, and none appeared in string runs.
- Key custom fields by (class, name) taken from metadata, not from `.fwdata` text.
- The full read is cheap: 26.7 s for 826k reads on Mbugwe, so per-object field reads need no sampling.
