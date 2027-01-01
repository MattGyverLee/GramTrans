"""Feature 035 -- T045i: the class-agnostic field reader, the reworked census,
the CellarPropertyType-driven rules, the per-class R7 claims and the extended
EXPECTED_DIVERGENT roster.

NO FLEx project and NO LCM: the reader is driven through injected fakes shaped
exactly like the live objects measured in the cycle-12 probe (ITsString with
``Length``/``RunCount``/``get_RunText``/``get_Properties``; ITsTextProps with
``GetIntProp(i) -> (val, tpt, var)``; ``get_MultiStringProp`` with
``GetStringFromIndex(i) -> (ts, ws)``). The live read is exercised by the
read-only smoke recorded in reviews/cycle12-programmer-t045i.md.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[2]
for _p in (_REPO / "debug", _REPO / "src", _REPO / "tests" / "integration"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from fullsweep import census as CE                      # noqa: E402
from fullsweep import coverage as C                     # noqa: E402
from fullsweep import field_reader as FR                # noqa: E402
from fullsweep import fieldplane as FP                  # noqa: E402

G1 = "11111111-1111-1111-1111-111111111111"
G2 = "22222222-2222-2222-2222-222222222222"
G3 = "33333333-3333-3333-3333-333333333333"

HANDLES = {999000001: "en", 999000003: "etu"}


# ---------------------------------------------------------------------------
# Fakes shaped like the live LCM objects
# ---------------------------------------------------------------------------

class FakeProps:
    def __init__(self, ints=(), strs=()):
        self._i, self._s = list(ints), list(strs)

    IntPropCount = property(lambda self: len(self._i))
    StrPropCount = property(lambda self: len(self._s))

    def GetIntProp(self, i):
        return self._i[i]            # (val, tpt, var)

    def GetStrProp(self, i):
        return self._s[i]            # (val, tpt)


class FakeTs:
    def __init__(self, runs):
        self._runs = runs            # [(text, FakeProps)]

    Length = property(lambda self: sum(len(t) for t, _ in self._runs))
    RunCount = property(lambda self: len(self._runs))

    def get_RunText(self, i):
        return self._runs[i][0]

    def get_Properties(self, i):
        return self._runs[i][1]


def ts(text, ws=999000001, extra_ints=(), strs=()):
    return FakeTs([(text, FakeProps([(ws, 1, 0), *extra_ints], strs))])


class FakeMulti:
    def __init__(self, alts):
        self._alts = alts            # [(ts, ws)]

    StringCount = property(lambda self: len(self._alts))

    def GetStringFromIndex(self, i):
        return self._alts[i]


class FakeMdc:
    def __init__(self, classes):
        # classes: {name: [(flid, name, type, virtual, custom)]}
        self._clid = {n: 100 + i for i, n in enumerate(classes)}
        self._fields = {self._clid[n]: [f[0] for f in fs] for n, fs in classes.items()}
        self._meta = {f[0]: f[1:] for fs in classes.values() for f in fs}

    def GetClassId(self, name):
        if name not in self._clid:
            raise KeyError(name)
        return self._clid[name]

    def GetFields(self, clid, _inc, _flt):
        return self._fields[clid]

    def get_IsVirtual(self, flid):
        return self._meta[flid][2]

    def GetFieldName(self, flid):
        return self._meta[flid][0]

    def GetFieldType(self, flid):
        return self._meta[flid][1]

    def IsCustom(self, flid):
        return self._meta[flid][3]


class FakeSda:
    def __init__(self, store):
        self.store = store           # {(hvo, flid): value}

    def _get(self, hvo, flid, default):
        return self.store.get((hvo, flid), default)

    def get_BooleanProp(self, h, f): return self._get(h, f, False)
    def get_IntProp(self, h, f): return self._get(h, f, 0)
    def get_TimeProp(self, h, f): return self._get(h, f, 0)
    def get_GuidProp(self, h, f): return self._get(h, f, G1)
    def get_UnknownProp(self, h, f): return self._get(h, f, None)
    def get_StringProp(self, h, f): return self._get(h, f, None)
    def get_UnicodeProp(self, h, f): return self._get(h, f, None)
    def get_MultiStringProp(self, h, f): return self._get(h, f, FakeMulti([]))
    def get_ObjectProp(self, h, f): return self._get(h, f, 0)
    def get_VecSize(self, h, f): return len(self._get(h, f, []))
    def get_VecItem(self, h, f, i): return self._get(h, f, [])[i]


T = FR  # brevity

#: one field of every one of the 16 measured types, plus a custom one and a
#: virtual one (which must NOT be read).
THING_FIELDS = [
    (101, "Guid", T.CPT_GUID, False, False),
    (102, "ClassID", T.CPT_INTEGER, False, False),
    (104, "OwningFlid", T.CPT_INTEGER, False, False),
    (105, "OwnOrd", T.CPT_INTEGER, False, False),
    (1001, "Flag", T.CPT_BOOLEAN, False, False),
    (1002, "Count", T.CPT_INTEGER, False, False),
    (1003, "DateModified", T.CPT_TIME, False, False),
    (1004, "Born", T.CPT_GENDATE, False, False),
    (1005, "StyleRules", T.CPT_BINARY, False, False),
    (1006, "Note", T.CPT_STRING, False, False),
    (1007, "Gloss", T.CPT_MULTISTRING, False, False),
    (1008, "Version", T.CPT_UNICODE, False, False),
    (1009, "Name", T.CPT_MULTIUNICODE, False, False),
    (1010, "Owned", T.CPT_OWNING_ATOM, False, False),
    (1011, "Ref", T.CPT_REFERENCE_ATOM, False, False),
    (1012, "OwnedColl", T.CPT_OWNING_COLLECTION, False, False),
    (1013, "RefColl", T.CPT_REFERENCE_COLLECTION, False, False),
    (1014, "OwnedSeq", T.CPT_OWNING_SEQUENCE, False, False),
    (1015, "RefSeq", T.CPT_REFERENCE_SEQUENCE, False, False),
    (5001500, "Target Equivalent", T.CPT_STRING, False, True),
    (20000001, "Computed", T.CPT_MULTISTRING, True, False),
]


def make_reader(store=None, *, classes=None, gendate=None, resolve=None,
                handles=None, owners=None):
    mdc = FakeMdc(classes or {"Thing": THING_FIELDS})
    sda = FakeSda(store or {})
    guids = {1: G1, 2: G2, 3: G3}
    hvos = {v: k for k, v in guids.items()}
    return FR.FieldReader(
        mdc, sda, type_filter_all=-1,
        handle_to_tag=HANDLES if handles is None else handles,
        guid_of_hvo=lambda h: guids[h], hvo_of_guid=lambda g: hvos[g],
        read_gendate=gendate or (lambda hvo, name: None),
        resolve_handle=resolve)


# ===========================================================================
# (a) the reader
# ===========================================================================

def test_every_stored_field_is_read_including_the_base_fields():
    """No flid < 200 ceiling: Guid 101, ClassID 102, OwningFlid 104, OwnOrd 105
    are read like any other field (the roster excludes them, not a heuristic)."""
    r = make_reader()
    names = r.schema("Thing").field_names
    assert set(FR.BASE_FIELDS) <= names
    assert {"Flag", "Count", "Note", "Gloss", "OwnedSeq"} <= names


def test_a_virtual_field_is_excluded():
    r = make_reader()
    assert "Computed" not in r.schema("Thing").field_names
    assert "Computed" not in r.read_object("Thing", G1)


def test_a_sparse_object_returns_every_key_and_does_not_raise():
    """An object with nothing set: every key is present (None/empty), none
    missing. This is what makes 'keys differ from the class field set' a
    reader bug rather than sparseness."""
    r = make_reader()
    obj = r.read_object("Thing", G1)
    assert set(obj) == r.schema("Thing").field_names
    assert obj["Note"] is None and obj["Gloss"] == {} and obj["Owned"] is None
    assert obj["OwnedColl"] == frozenset() and obj["OwnedSeq"] == []
    assert obj["Born"] is None and obj["StyleRules"] is None


def test_unknown_cellar_type_raises_and_is_not_skipped():
    """The probe's _SKIP silently dropped StPara.StyleRules. Here a type outside
    the 16 measured ones (Numeric = 3) raises, naming class and field."""
    fields = THING_FIELDS + [(1099, "Odd", 3, False, False)]
    r = make_reader(classes={"Thing": fields})
    with pytest.raises(FR.UnknownCellarTypeError, match=r"Thing\.Odd"):
        r.schema("Thing")


def test_unknown_class_and_empty_class_raise():
    r = make_reader(classes={"Empty": [(20000001, "V", T.CPT_BOOLEAN, True, False)]})
    with pytest.raises(FR.FieldReaderError, match="no class"):
        r.schema("Nope")
    with pytest.raises(FR.FieldReaderError, match="no stored fields"):
        r.schema("Empty")


def test_guid_atoms_collections_and_sequences_are_canonicalised():
    """hvo 0 -> None; collections are SETS (compared on membership), sequences
    are LISTS in stored order."""
    store = {(1, 1010): 2, (1, 1011): 0, (1, 1012): [3, 2], (1, 1013): [2],
             (1, 1014): [3, 2], (1, 1015): [2, 3]}
    obj = make_reader(store).read_object("Thing", G1)
    assert obj["Owned"] == G2 and obj["Ref"] is None
    assert obj["OwnedColl"] == frozenset({G2, G3})
    assert isinstance(obj["OwnedColl"], frozenset)
    assert obj["OwnedSeq"] == [G3, G2] and isinstance(obj["OwnedSeq"], list)
    assert obj["RefSeq"] == [G2, G3]


def test_multistring_is_keyed_by_language_tag_and_drops_empty_alternatives():
    store = {(1, 1007): FakeMulti([(ts("hello"), 999000001),
                                   (ts(""), 999000003),
                                   (ts("salam", 999000003), 999000003)])}
    obj = make_reader(store).read_object("Thing", G1)
    assert obj["Gloss"] == {"en": "hello", "etu": "salam"}


def test_a_none_or_length_zero_alternative_is_absent():
    store = {(1, 1009): FakeMulti([(None, 999000001), (ts(""), 999000003)])}
    assert make_reader(store).read_object("Thing", G1)["Name"] == {}


def test_a_string_is_a_one_alternative_multistring_keyed_by_its_first_run_ws():
    store = {(1, 1006): ts("note", 999000003)}
    assert make_reader(store).read_object("Thing", G1)["Note"] == {"etu": "note"}


def test_unicode_empty_and_none_are_both_absent():
    r = make_reader({(1, 1008): ""})
    assert r.read_object("Thing", G1)["Version"] is None
    r = make_reader({(1, 1008): "4.1"})
    assert r.read_object("Thing", G1)["Version"] == "4.1"


def test_time_is_stored_raw_as_an_int():
    obj = make_reader({(1, 1003): 13419019823877}).read_object("Thing", G1)
    assert obj["DateModified"] == 13419019823877


def test_gendate_is_read_through_the_object_model_not_the_sda():
    """get_IntProp RAISES on a GenDate flid; the injected object-model read is
    the only route. A fake sda that raises proves it is never asked."""
    r = make_reader(gendate=lambda hvo, name: {"Year": 1990, "Month": 0, "Day": 0,
                                               "Precision": "Exact", "IsAD": True}
                    if name == "Born" else None)

    def boom(*_a):
        raise RuntimeError("GenDate must not go through the sda")
    r._sda.get_IntProp = boom
    r._sda.get_TimeProp = boom
    # only Born is under test: read it directly
    f = r.schema("Thing").fields["Born"]
    assert r._read(1, "Thing", f)["Year"] == 1990


def test_binary_text_props_are_rendered_and_a_foreign_binary_raises():
    props = FakeProps(strs=[("Normal", 133)])
    obj = make_reader({(1, 1005): props}).read_object("Thing", G1)
    assert obj["StyleRules"] == FR.RUN_PROP_MARK + "[s133=Normal]"
    with pytest.raises(FR.FieldReaderError, match="not an ITsTextProps"):
        make_reader({(1, 1005): b"\x00\x01"}).read_object("Thing", G1)


def test_custom_fields_are_keyed_by_class_and_name_not_flid():
    """Flids differ per project (5016500 vs 5002500 ...); the name is the key."""
    a = make_reader().schema("Thing")
    other = [f if f[1] != "Target Equivalent" else (7777777, *f[1:])
             for f in THING_FIELDS]
    b = make_reader(classes={"Thing": other}).schema("Thing")
    assert a.custom_fields() == b.custom_fields() == ("Target Equivalent",)
    assert a.fields["Target Equivalent"].flid != b.fields["Target Equivalent"].flid


def test_ws_handle_in_run_props_is_translated_to_a_tag_and_unresolvable_raises():
    # a run in a DIFFERENT ws than its alternative: the ws annotation is a TAG
    mixed = FakeTs([(" a ", FakeProps([(999000001, 1, 0)])),
                    ("b", FakeProps([(999000003, 1, 0)]))])
    v = FR.ts_to_value(mixed, HANDLES, alt_tag="en")
    assert v == " a b" + FR.RUN_PROP_MARK + "[ws=etu]"
    assert "99900000" not in v
    with pytest.raises(FR.FieldReaderError, match="999000009"):
        FR.ts_to_value(ts("x", 999000009), HANDLES, alt_tag="en")


def test_a_handle_missing_from_the_project_list_resolves_through_the_fallback():
    """Measured: StTxtPara.Contents has runs in etu-x-Eastern (999000005), which
    is NOT in the project's own writing-system list."""
    r = make_reader({(1, 1006): ts("x", 999000005)},
                    resolve=lambda h: {999000005: "etu-x-Eastern"}.get(h))
    assert make_reader  # silence linters
    assert r.read_object("Thing", G1)["Note"] == {"etu-x-Eastern": "x"}


def test_a_magic_ws_inside_a_run_is_kept_as_a_marker_not_dropped():
    v = FR.ts_to_value(FakeTs([("x", FakeProps([(-1, 1, 0)]))]), HANDLES,
                       alt_tag="en")
    assert v == "x" + FR.RUN_PROP_MARK + "[ws=magic:-1]"


def test_object_data_in_a_run_is_compared_verbatim():
    """(d): a hyperlink that embeds the SOURCE project's name must survive into
    the value so the comparison can see it differ from the target's."""
    link = "silfw://localhost/link?database=Source%20Proj&tag=&id=1"
    a = FR.ts_to_value(ts("see", strs=[(link, 6)]), HANDLES, alt_tag="en")
    b = FR.ts_to_value(ts("see", strs=[(link.replace("Source", "Target"), 6)]),
                       HANDLES, alt_tag="en")
    assert "Source%20Proj" in a and a != b


def test_int_prop_variation_is_part_of_the_value():
    a = FR.ts_to_value(ts("x", extra_ints=[(10, 6, 0)]), HANDLES, alt_tag="en")
    b = FR.ts_to_value(ts("x", extra_ints=[(10, 6, 1)]), HANDLES, alt_tag="en")
    assert a != b and "i6=10" in a and "i6=10@1" in b


def test_owner_placement_is_derived_owner_guid_plus_owning_field_name():
    r = make_reader({(1, 103): 2, (1, 104): 1014}, classes={
        "Thing": THING_FIELDS})
    r._mdc._meta[1014] = ("OwnedSeq",) + r._mdc._meta[1014][1:]
    assert r.owner_placement("Thing", G1) == (G2, "OwnedSeq")
    assert r.read_object("Thing", G1)[FR.DERIVED_PLACEMENT_FIELD] == {
        "owner": G2, "field": "OwnedSeq"}
    unowned = make_reader({(1, 103): 0}).read_object("Thing", G1)
    assert unowned[FR.DERIVED_PLACEMENT_FIELD] is None


def test_a_read_failure_is_attributed_not_silent():
    r = make_reader()
    r._sda.get_BooleanProp = lambda h, f: (_ for _ in ()).throw(ValueError("x"))
    with pytest.raises(FR.FieldReaderError, match=r"Thing\.Flag"):
        r.read_object("Thing", G1)


# ===========================================================================
# (b) the census rework
# ===========================================================================

def _roster(tmp_path, entries=(), **kw):
    doc = {"schema_version": 1, "entries": [
        {"class": c, "field": f, "rationale": "r"} for c, f in entries]}
    doc.update(kw)
    p = tmp_path / "expected-divergent.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    return CE.load_expected_divergent(p)


def test_compared_is_model_minus_roster_excluded(tmp_path):
    r = _roster(tmp_path, [("C", "DateCreated")])
    cov = CE.class_field_coverage("C", ["DateCreated", "Form", "Gloss"], r)
    assert cov.compared == ("Form", "Gloss")
    assert cov.roster_excluded == ("DateCreated",)
    assert not hasattr(cov, "engine_omitted") and not hasattr(cov, "syncable_fields")


def test_a_roster_entry_naming_a_non_model_field_raises(tmp_path):
    r = _roster(tmp_path, [("C", "Ghost")])
    with pytest.raises(CE.CensusContractError, match="Ghost"):
        CE.class_field_coverage("C", ["Form"], r)


def test_an_object_whose_keys_differ_from_the_class_field_set_raises(tmp_path):
    r = _roster(tmp_path)
    with pytest.raises(CE.CensusContractError, match="reader bug"):
        CE.census_fields({"C": ["g"]}, roster=r,
                         field_source=lambda c, g: (["A", "B"], {"A": 1}))
    with pytest.raises(CE.CensusContractError, match="extra"):
        CE.census_fields({"C": ["g"]}, roster=r,
                         field_source=lambda c, g: (["A"], {"A": 1, "Z": 2}))


def test_two_objects_must_agree_on_the_class_field_set(tmp_path):
    r = _roster(tmp_path)
    sets = {"g1": ["A"], "g2": ["A", "B"]}
    with pytest.raises(CE.CensusContractError, match="disagrees with itself"):
        CE.census_fields({"C": ["g1", "g2"]}, roster=r, field_source=lambda c, g: (
            sets[g], {k: 1 for k in sets[g]}))


def test_carrier_b_tag_is_stripped_per_alternative(tmp_path):
    """Description is a multistring now, so the strip must reach INSIDE it."""
    r = _roster(tmp_path, tag_stripping={"carrier_b": {
        "fields": ["Description"], "line_marker": "[GT-Tag]: "}})
    v = {"en": "prose\n[GT-Tag]: GT|a|b|c", "etu": "[GT-Tag]: GT|only"}
    c = CE.census_fields({"Text": ["g"]}, roster=r,
                         field_source=lambda cl, g: (["Description"], {"Description": v}))
    assert c.values["Text"]["g"]["Description"] == {"en": "prose"}


def test_coverage_block_carries_field_types_and_custom_fields(tmp_path):
    r = _roster(tmp_path)
    reader = make_reader()
    c = CE.census_fields({"Thing": [G1]}, roster=r, field_source=reader.field_source,
                         schema_source=reader.schema)
    cov = c.coverage["Thing"]
    assert cov.field_types["Gloss"] == "MultiString"
    assert cov.field_types[FR.DERIVED_PLACEMENT_FIELD] == "DerivedPlacement"
    assert cov.custom_fields == ("Target Equivalent",)


def test_field_loss_block_says_unseeded_not_zero_and_reuses_growth():
    counters = {"C": {"A": {"performed": 3, "findings": 2, "refused": 0},
                      "B": {"performed": 3, "findings": 0, "refused": 1}}}
    blk = CE.field_loss_block(counters, previous_lost={"C": []})
    assert blk["lost_by_field"] == {"C": ["A"]}
    assert blk["ledger_covered_by_field"] == "unseeded" == CE.LEDGER_UNSEEDED
    assert blk["ledger_covered_by_field"] != 0
    assert blk["ledger_growth_since_previous_run"] == "unseeded"
    assert blk["lost_growth_since_previous_run"]["coverage_reduced"] is True
    assert blk["lost_growth_since_previous_run"]["grew"] == {"C": ["A"]}
    # once a ledger exists, the SAME growth function runs on that half
    seeded = CE.field_loss_block(counters, ledger_covered={"C": ["A"]},
                                 previous_ledger_covered={"C": []})
    assert seeded["ledger_growth_since_previous_run"]["grew"] == {"C": ["A"]}


def test_field_loss_block_unmeasured_says_not_measured():
    blk = CE.field_loss_block(None)
    assert blk["lost_by_field"] == "not measured"
    assert blk["ledger_covered_by_field"] == "unseeded"


# ===========================================================================
# the rules are chosen from CellarPropertyType
# ===========================================================================

def _cmp(cls, field, src, tgt, ftype):
    from fullsweep import compare
    return FP.compare_field(
        cls, field, src, tgt, ws_mapping=compare.build_writing_system_mapping(
            ["en"], ["en"]), target_ws_tags=("en",), field_type=ftype)


def test_owning_sequence_is_ordered_even_though_the_name_has_no_suffix():
    """Bare MDC names carry no OS/RS suffix, so without the type the order rule
    raised on every sequence field. A scramble must now be a finding."""
    r = _cmp("LexEntry", "Senses", [G1, G2], [G2, G1], "OwningSequence")
    assert r.performed and r.rule == FP.RULE_ORDER and r.is_finding


def test_a_collection_is_unordered_and_a_sequence_roster_key_still_holds():
    assert not _cmp("WfiWordform", "Analyses", frozenset({G1, G2}),
                    frozenset({G2, G1}), "OwningCollection").is_finding
    # FR-082's roster is keyed on SensesOS / MorphBundlesOS: the suffix is
    # reconstructed from the TYPE, so those keys still match.
    assert _cmp("WfiAnalysis", "MorphBundles", [G1, G2], [G2, G1],
                "OwningSequence").is_finding


def test_a_string_moving_writing_systems_is_not_compared_as_bare_text():
    r = _cmp("LexSense", "Source", {"en": "x"}, {"zz": "x"}, "String")
    assert r.rule == FP.RULE_WS and r.is_finding


def test_a_shape_the_declared_type_cannot_produce_is_a_finding_never_a_pass():
    r = _cmp("LexSense", "Gloss", "plain text", "plain text", "MultiString")
    assert r.rule == FP.RULE_UNCLASSIFIED and r.is_finding


def test_an_unknown_cellar_type_is_a_finding_never_a_pass():
    r = _cmp("C", "F", "x", "x", "Numeric")
    assert r.rule == FP.RULE_UNCLASSIFIED and r.is_finding


def test_an_undeclared_integer_is_still_refused_under_the_type_path():
    r = _cmp("LexSense", "Count", 3, 4, "Integer")
    assert not r.performed and "FR-078" in r.reason


def test_a_declared_numeric_integer_is_compared_under_the_type_path():
    assert _cmp("LexEntry", "HomographNumber", 1, 2, "Integer").is_finding


def test_owner_placement_mismatch_is_a_finding():
    a = {"owner": G1, "field": "Senses"}
    assert _cmp("LexSense", FR.DERIVED_PLACEMENT_FIELD, a, dict(a, field="X"),
                "DerivedPlacement").is_finding
    assert not _cmp("LexSense", FR.DERIVED_PLACEMENT_FIELD, a, dict(a),
                    "DerivedPlacement").is_finding


def test_there_is_a_kind_for_every_type_the_reader_can_emit():
    assert set(FR.SCHEMA_TYPE_NAMES.values()) <= set(FP.KIND_BY_CELLAR_TYPE)


# ===========================================================================
# (c) the roster, as shipped
# ===========================================================================

def _shipped():
    return json.loads(Path(CE.DEFAULT_ROSTER_PATH).read_text(encoding="utf-8"))


def _floor():
    return C.load_coverage_floor()


def test_base_fields_are_excluded_on_all_82_in_scope_classes():
    # T073: 80 -> 78 (CmPerson/CmDomainQ left in_scope_classes); #309:
    # +FsOpenFeature; #310: +VirtualOrdering; #311: +StStyle; #312: +CmBaseAnnotation.
    # rows are RETAINED (see CONTRACT_CLASS_COUNT in test_035_compare.py).
    roster = CE.load_expected_divergent()
    floor = _floor()
    assert len(floor.in_scope_classes) == 82
    for cls in floor.in_scope_classes:
        for f in FR.BASE_FIELDS:
            assert roster.is_roster_excluded(cls, f), (cls, f)


#: The 27 Time fields across the 80 in-scope classes, measured live (probe item
#: 3 and the cycle-12 smoke): 13 classes with DateCreated+DateModified, plus
#: StText.DateModified. Transcribed, not derived from the roster.
TIME_FIELDS = (
    [(c, f) for c in ("CmAnthroItem", "CmPerson", "CmPossibility",
                      "CmSemanticDomain", "LexEntry", "LexEntryInflType",
                      "LexEntryType", "LexRefType", "MoMorphType",
                      "PartOfSpeech", "PhPhonRuleFeat", "ReversalIndex", "Text")
     for f in ("DateCreated", "DateModified")]
    + [("StText", "DateModified")])


def test_all_27_time_fields_are_excluded_including_the_four_that_were_missing():
    assert len(TIME_FIELDS) == 27
    roster = CE.load_expected_divergent()
    for cls, f in TIME_FIELDS:
        assert roster.is_roster_excluded(cls, f), (cls, f)
    for cls in ("CmAnthroItem", "PhPhonRuleFeat"):
        for f in ("DateCreated", "DateModified"):
            assert roster.is_roster_excluded(cls, f)


def test_parse_is_current_is_excluded_and_spelling_status_stays_compared():
    roster = CE.load_expected_divergent()
    assert roster.is_roster_excluded("StTxtPara", "ParseIsCurrent")
    assert not roster.is_roster_excluded("WfiWordform", "SpellingStatus")
    assert "SpellingStatus" in roster.compared_not_excluded["WfiWordform"]


def test_governs_lines_no_longer_cite_the_syncable_omission():
    doc = _shipped()
    text = " ".join(doc["governs"])
    assert "GetSyncableProperties omits" not in text
    assert "T045i" in text
    for e in doc["compared_not_excluded"]:
        assert "GetSyncableProperties surface omits it" not in e.get("why_compared", "")


def test_owner_placement_is_not_on_the_roster():
    """FR-060: the raw OwningFlid is excluded, the owner's identity is NOT."""
    roster = CE.load_expected_divergent()
    for cls in roster.excluded:
        assert not roster.is_roster_excluded(cls, FR.DERIVED_PLACEMENT_FIELD)


# ===========================================================================
# R7: the claims are conditional PER CLASS, driven by measurement
# ===========================================================================

def _survey(floor):
    return {c: 1 for c in floor.in_scope_classes if c not in floor.known_absent_names}


def _rows(rpt):
    return {r["class"]: r for r in rpt.as_dict()["per_class"]}


def test_only_a_class_with_comparisons_performed_is_claimed_compared():
    floor = _floor()
    survey = _survey(floor)
    rpt = C.classify_coverage(floor, survey=survey,
                              comparisons={"PhCode": 7, "CmTranslation": 0})
    rows = _rows(rpt)
    assert rows["PhCode"]["coverage_claim"] == "compared"
    assert rows["PhCode"]["field_loss"] == "measured"
    assert rows["CmTranslation"]["coverage_claim"] == "listed, not compared"
    assert rows["CmTranslation"]["field_loss"] == "not measured"
    assert rows["MoAffixProcess"]["coverage_claim"] == "listed, not compared"


def test_a_caller_that_said_nothing_about_comparisons_earns_no_compared_claim():
    floor = _floor()
    rpt = C.classify_coverage(floor, survey=_survey(floor), comparisons=None)
    assert {r["coverage_claim"] for r in rpt.as_dict()["per_class"]} == {
        "listed, not compared"}


def test_out_classes_stay_listed_not_compared_even_when_the_reader_could_read_them():
    floor = _floor()
    survey = dict(_survey(floor), Note=5)
    rpt = C.classify_coverage(floor, survey=survey,
                              comparisons={c: 9 for c in floor.in_scope_classes})
    d = rpt.as_dict()
    assert [x["class"] for x in d["present_unmeasured"]] == ["Note"]
    assert d["present_unmeasured"][0]["coverage_claim"] == "listed, not compared"
    assert d["present_unmeasured"][0]["field_loss"] == "not measured"
    # and the report as a whole never says "compared" while OUT classes exist
    assert d["coverage_claim"] == "listed, not compared"
    assert d["field_loss"] == "not measured"
    assert d["claim_counts"]["listed, not compared"] >= len(floor.excluded_present_unmeasured)


def test_a_class_with_only_roster_excluded_fields_never_reads_compared():
    """Base-field exclusion matters here: Guid would always compare equal on a
    GUID-matched pair and would otherwise make a class read 'compared' on the
    strength of its own identity. Zero comparisons performed -> not compared."""
    floor = _floor()
    rpt = C.classify_coverage(floor, survey=_survey(floor),
                              comparisons={"PhCode": 0})
    assert _rows(rpt)["PhCode"]["coverage_claim"] == "listed, not compared"
    assert _rows(rpt)["PhCode"]["bucket"] == C.BUCKET_NEVER_ATTEMPTED


# ===========================================================================
# Cycle 14 item 3 -- CmCell.Contents hard crash (ORC object data)
# ===========================================================================

class _HardCrash(BaseException):
    """Stands in for the uncatchable System.NullReferenceException that kills
    the process: BaseException, so no ``except Exception`` can swallow it."""


class _CrashingProps(FakeProps):
    def GetStrProp(self, i):
        raise _HardCrash("direct GetStrProp(%d) on an undecodable ORC payload" % i)


def test_the_live_reader_never_calls_the_direct_getstrprop():
    """The reader must route every run str property through its injected
    ``str_prop`` (``lcm_str_prop`` live). A reader that fell back to the plain
    ``props.GetStrProp`` would take the process down on CmCell.Contents."""
    orc = FakeTs([("Matches ", FakeProps([(999000001, 1, 0)])),
                  ("\ufffc", _CrashingProps([(999000001, 1, 0)], [("raw", 6)]))])
    reader = make_reader({(1, 1006): orc, (1, 1009): FakeMulti([(orc, 999000001)])})
    with pytest.raises(_HardCrash):                   # control: the direct call crashes
        reader.read_object("Thing", G1)
    reader._str_prop = lambda props, i: ("odt3:" + G2, 6)   # what lcm_str_prop yields
    out = reader.read_object("Thing", G1)
    assert "s6=odt3:" + G2 in out["Note"]["en"]
    assert "s6=odt3:" + G2 in out["Name"]["en"]


@pytest.fixture
def fake_clr(monkeypatch):
    """Just enough of System / SIL.LCModel.Core.Text for ``lcm_str_prop``."""
    import types

    class _Arr:
        def __class_getitem__(cls, _t):
            return lambda items: list(items)

    system = types.ModuleType("System")
    system.Array, system.Int32, system.Object = _Arr, int, object
    text = types.ModuleType("SIL.LCModel.Core.Text")
    state = {"guid": G2, "odt": 3, "fail": False}

    class _Utils:
        @staticmethod
        def GetGuidFromProps(props, _types):
            if state["fail"]:
                raise ValueError("no guid")
            return state["guid"], state["odt"]

    text.TsStringUtils = _Utils
    for name, mod in (("System", system), ("SIL", types.ModuleType("SIL")),
                      ("SIL.LCModel", types.ModuleType("SIL.LCModel")),
                      ("SIL.LCModel.Core", types.ModuleType("SIL.LCModel.Core")),
                      ("SIL.LCModel.Core.Text", text)):
        monkeypatch.setitem(sys.modules, name, mod)
    return state


class _ReflectedProps:
    """``props.GetType().GetMethod('GetStrProp').Invoke(props, args)`` with the
    ``out`` tpt written into ``args[1]``, raising like pythonnet does."""

    def __init__(self, value, tpt, undecodable):
        self._v, self._t, self._u = value, tpt, undecodable

    def GetType(self):
        outer = self

        class _M:
            def Invoke(self, _props, args):
                args[1] = outer._t
                if outer._u:
                    raise UnicodeDecodeError("utf-16-le", b"\x00", 0, 1, "unexpected end of data")
                return outer._v
        return type("T", (), {"GetMethod": staticmethod(lambda _n: _M())})


def test_undecodable_object_data_renders_from_the_typed_guid(fake_clr):
    props = _ReflectedProps(None, FR.KTPT_OBJECT_DATA, undecodable=True)
    assert FR.lcm_str_prop(props, 0) == ("odt3:" + G2, 6)


def test_decodable_object_data_renders_the_same_way(fake_clr):
    props = _ReflectedProps("\x01garbled", FR.KTPT_OBJECT_DATA, undecodable=False)
    assert FR.lcm_str_prop(props, 0) == ("odt3:" + G2, 6)


def test_undecodable_object_data_with_no_typed_guid_raises_not_skips(fake_clr):
    fake_clr["fail"] = True
    props = _ReflectedProps(None, FR.KTPT_OBJECT_DATA, undecodable=True)
    with pytest.raises(FR.FieldReaderError):
        FR.lcm_str_prop(props, 0)


def test_decodable_object_data_with_no_typed_guid_falls_back_to_the_plain_value(fake_clr):
    """field_reader fallback (tpt 6): the typed-GUID call fails but the value
    DID decode, so nothing is lost -- the plain value is returned verbatim
    rather than raising (raising is reserved for the undecodable case)."""
    fake_clr["fail"] = True
    props = _ReflectedProps("plain-link-text", FR.KTPT_OBJECT_DATA, undecodable=False)
    assert FR.lcm_str_prop(props, 0) == ("plain-link-text", FR.KTPT_OBJECT_DATA)


def test_any_other_undecodable_str_property_raises_not_skips(fake_clr):
    props = _ReflectedProps(None, 99, undecodable=True)
    with pytest.raises(FR.FieldReaderError, match="Refusing to skip"):
        FR.lcm_str_prop(props, 0)


def test_an_ordinary_str_property_passes_through(fake_clr):
    props = _ReflectedProps("Heading 1", 21, undecodable=False)
    assert FR.lcm_str_prop(props, 0) == ("Heading 1", 21)
