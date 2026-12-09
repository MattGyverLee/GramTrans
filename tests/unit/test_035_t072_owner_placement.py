"""Feature 035 -- T072: the identity-aware ``OwnerPlacement`` owner rule.

The derived ``OwnerPlacement`` key is ``{"owner": owner GUID, "field": owning
field name}``. Before T072 the owner GUID was compared verbatim, so a child of
an owner that is the SAME object by identity but carries a different GUID in
the two projects (LangProject, LexDb, the possibility lists hanging off them)
was reported as re-parented. These tests pin the rule that replaced it:

* the four identity paths compare EQUAL -- GUID-equal, singleton,
  atomic-owning chain (one and two levels), natural key through the remap
  record;
* a genuinely re-parented object is a FINDING;
* an unresolvable owner is a FINDING, never silently equal;
* a natural-key-roster owner with no remap record is REFUSED (neither a pass
  nor a finding).

NO FLEx project and NO LCM. The owner indexes are plain dicts, the reader and
the project are fakes, and the gather is driven through the same injection
points the other gather tests use. Nothing here reads a FieldWorks projects
folder; the autouse fixture below pins that.
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

_REPO = Path(__file__).resolve().parents[2]
for _p in (_REPO, _REPO / "src", _REPO / "tests" / "integration"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from debug.fullsweep import compare                         # noqa: E402
from debug.fullsweep import field_reader as FR              # noqa: E402
from debug.fullsweep import fieldplane as FP                # noqa: E402
from debug.fullsweep import identity as ID                  # noqa: E402

PLACEMENT = FR.DERIVED_PLACEMENT_FIELD


@pytest.fixture(autouse=True)
def _hermetic_projects_root(monkeypatch, tmp_path_factory):
    """No test here may depend on a real FieldWorks install (absent on CI):
    the single-authority projects root is pointed at an empty tmp dir."""
    root = tmp_path_factory.mktemp("projects_root")
    monkeypatch.setenv("GRAMTRANS_PROJECTS_ROOT", str(root))


def _g(n: int) -> str:
    return "%08x-0000-4000-8000-%012x" % (n, n)


# Source-side GUIDs
S_LP, S_LEXDB, S_LIST, S_USAGE = _g(0x101), _g(0x102), _g(0x103), _g(0x104)
S_ENTRY_A, S_ENTRY_B = _g(0x105), _g(0x106)
S_POS, S_RI, S_FEAT, S_CUSTOM = _g(0x107), _g(0x108), _g(0x109), _g(0x10A)
S_CUSTOM_ANN = _g(0x10B)
# Target-side GUIDs: the same objects BY IDENTITY, different GUIDs
T_LP, T_LEXDB, T_LIST, T_USAGE = _g(0x201), _g(0x202), _g(0x203), _g(0x204)
T_ENTRY_A, T_ENTRY_B = _g(0x205), _g(0x206)
T_POS, T_RI, T_FEAT, T_CUSTOM = _g(0x207), _g(0x208), _g(0x209), _g(0x20A)
T_CUSTOM_ANN = _g(0x20B)
# Present under the SAME GUID in both projects
G_SHARED_ENTRY = _g(0x301)
# The compared (in-scope) children
G_CHILD, G_CHILD_2, G_CHILD_3 = _g(0x401), _g(0x402), _g(0x403)
G_ABSENT = _g(0x999)


def _e(cls, owner=None, field=None, ftype=None) -> dict:
    return {"class": cls, "owner": owner, "field": field, "field_type": ftype}


def _source_index() -> dict:
    return {
        S_LP: _e("LangProject"),
        S_LEXDB: _e("LexDb", S_LP, "LexDb", "OwningAtom"),
        S_LIST: _e("CmPossibilityList", S_LEXDB, "SenseTypes", "OwningAtom"),
        S_USAGE: _e("CmPossibilityList", S_LEXDB, "UsageTypes", "OwningAtom"),
        S_ENTRY_A: _e("LexEntry", S_LEXDB, "Entries", "OwningCollection"),
        S_ENTRY_B: _e("LexEntry", S_LEXDB, "Entries", "OwningCollection"),
        G_SHARED_ENTRY: _e("LexEntry", S_LEXDB, "Entries", "OwningCollection"),
        S_POS: _e("PartOfSpeech", S_LIST, "Possibilities", "OwningSequence"),
        S_RI: _e("ReversalIndex", S_LEXDB, "ReversalIndexes", "OwningCollection"),
        # an atomic child of a natural-key-roster owner
        S_FEAT: _e("FsFeatStruc", S_POS, "DefaultFeatures", "OwningAtom"),
        # an UNOWNED, non-singleton object (a custom possibility list)
        S_CUSTOM: _e("CmPossibilityList"),
        S_CUSTOM_ANN: _e("CmAnnotationDefn", S_CUSTOM, "Header", "OwningAtom"),
    }


def _target_index() -> dict:
    return {
        T_LP: _e("LangProject"),
        T_LEXDB: _e("LexDb", T_LP, "LexDb", "OwningAtom"),
        T_LIST: _e("CmPossibilityList", T_LEXDB, "SenseTypes", "OwningAtom"),
        T_USAGE: _e("CmPossibilityList", T_LEXDB, "UsageTypes", "OwningAtom"),
        T_ENTRY_A: _e("LexEntry", T_LEXDB, "Entries", "OwningCollection"),
        T_ENTRY_B: _e("LexEntry", T_LEXDB, "Entries", "OwningCollection"),
        G_SHARED_ENTRY: _e("LexEntry", T_LEXDB, "Entries", "OwningCollection"),
        T_POS: _e("PartOfSpeech", T_LIST, "Possibilities", "OwningSequence"),
        T_RI: _e("ReversalIndex", T_LEXDB, "ReversalIndexes", "OwningCollection"),
        T_FEAT: _e("FsFeatStruc", T_POS, "DefaultFeatures", "OwningAtom"),
        T_CUSTOM: _e("CmPossibilityList"),
        T_CUSTOM_ANN: _e("CmAnnotationDefn", T_CUSTOM, "Header", "OwningAtom"),
    }


class _Roster:
    """Just ``admits`` -- the only surface the owner rule reads."""

    def __init__(self, *classes):
        self._classes = frozenset(classes)

    def admits(self, class_name):
        return class_name in self._classes


class _Remap:
    """Just ``target_for`` -- the lookup ``IdentityRemapRecord`` offers."""

    def __init__(self, pairs):
        self._pairs = dict(pairs)        # {(class, source guid): target guid}

    def target_for(self, class_name, source_guid):
        return self._pairs.get((class_name, source_guid))


ROSTER = _Roster("PartOfSpeech", "ReversalIndex")


def _resolve(src, tgt, **kw):
    kw.setdefault("source_index", _source_index())
    kw.setdefault("target_index", _target_index())
    return ID.resolve_owner_identity(src, tgt, **kw)


# ===========================================================================
# 1. THE PURE RULE -- the four identity paths
# ===========================================================================

def test_a_guid_equal_owner_is_the_same_object_by_identity():
    r = _resolve(G_SHARED_ENTRY, G_SHARED_ENTRY)
    assert r.same is True and r.basis == ID.OWNER_BASIS_IDENTITY


def test_guid_equality_needs_no_index_at_all():
    """Identity is authoritative: equal GUIDs are the same owner even for a
    caller that supplied no index (the legacy / unit path)."""
    r = ID.resolve_owner_identity(S_LP, S_LP, source_index=None,
                                  target_index=None)
    assert r.same is True and r.basis == ID.OWNER_BASIS_IDENTITY


def test_guid_equality_is_authoritative_even_for_a_roster_class():
    """FR-186: identity first, the natural key only as the fallback -- so an
    equal GUID is not refused for want of a remap record."""
    src, tgt = _source_index(), _target_index()
    tgt[S_POS] = tgt.pop(T_POS)
    r = ID.resolve_owner_identity(S_POS, S_POS, source_index=src,
                                  target_index=tgt, roster=ROSTER)
    assert r.same is True and r.basis == ID.OWNER_BASIS_IDENTITY


def test_a_singleton_langproject_with_different_guids_is_the_same_owner():
    r = _resolve(S_LP, T_LP)
    assert r.same is True and r.basis == ID.OWNER_BASIS_SINGLETON


def test_a_one_level_atomic_owning_chain_is_the_same_owner():
    """LangProject -> LexDb in the OwningAtom field ``LexDb``."""
    r = _resolve(S_LEXDB, T_LEXDB)
    assert r.same is True and r.basis == ID.OWNER_BASIS_ATOMIC_CHAIN


def test_a_two_level_atomic_owning_chain_is_the_same_owner():
    """LangProject -> LexDb (OwningAtom) -> CmPossibilityList (OwningAtom)."""
    r = _resolve(S_LIST, T_LIST)
    assert r.same is True and r.basis == ID.OWNER_BASIS_ATOMIC_CHAIN


def test_a_natural_key_owner_resolves_through_the_remap_record():
    remap = _Remap({("PartOfSpeech", S_POS): T_POS})
    r = _resolve(S_POS, T_POS, roster=ROSTER, remap_record=remap)
    assert r.same is True and r.basis == ID.OWNER_BASIS_NATURAL_KEY


def test_the_real_remap_record_is_accepted():
    """The duck-typed ``_Remap`` above is the same surface as the real
    ``IdentityRemapRecord`` -- proven here against the real one."""
    class _R(ID.NaturalKeyRoster):
        pass
    roster = _R({"PartOfSpeech": ID.RosterEntry(
        "PartOfSpeech", "name", True, "harness_error", "test")})
    remap = ID.IdentityRemapRecord(roster=roster)
    remap.record_substitution("PartOfSpeech", S_POS, T_POS, "noun")
    r = _resolve(S_POS, T_POS, roster=roster, remap_record=remap)
    assert r.same is True and r.basis == ID.OWNER_BASIS_NATURAL_KEY


# ===========================================================================
# 2. THE PURE RULE -- a genuinely different owner is NOT the same
# ===========================================================================

def test_a_different_owner_of_the_same_class_in_a_collection_is_not_the_same():
    """Two LexEntry objects in ``LexDb.Entries`` (a collection): nothing but a
    GUID can tell them apart, and the GUIDs differ."""
    r = _resolve(S_ENTRY_A, T_ENTRY_B)
    assert r.same is False and r.basis == ID.OWNER_BASIS_DIFFERENT
    assert r.reason


def test_an_atomic_chain_into_a_different_owning_field_is_not_the_same():
    """``LexDb.SenseTypes`` and ``LexDb.UsageTypes`` are both atomic lists of
    the same class under the same LexDb -- and they are different objects."""
    r = _resolve(S_LIST, T_USAGE)
    assert r.same is False and r.basis == ID.OWNER_BASIS_DIFFERENT


def test_an_atomic_chain_whose_roots_differ_is_not_the_same():
    """An OwningAtom child of two UNOWNED, non-singleton roots with different
    GUIDs: the chain is atomic all the way up, and the roots are still two
    different objects."""
    r = _resolve(S_CUSTOM_ANN, T_CUSTOM_ANN)
    assert r.same is False and r.basis == ID.OWNER_BASIS_DIFFERENT


def test_owners_of_different_classes_are_not_the_same():
    r = _resolve(S_LEXDB, T_LIST)
    assert r.same is False and r.basis == ID.OWNER_BASIS_DIFFERENT
    assert "LexDb" in r.reason and "CmPossibilityList" in r.reason


def test_a_remap_record_that_says_otherwise_is_not_the_same():
    remap = _Remap({("PartOfSpeech", S_POS): G_ABSENT})
    r = _resolve(S_POS, T_POS, roster=ROSTER, remap_record=remap)
    assert r.same is False and r.basis == ID.OWNER_BASIS_DIFFERENT
    empty = _resolve(S_POS, T_POS, roster=ROSTER, remap_record=_Remap({}))
    assert empty.same is False and empty.basis == ID.OWNER_BASIS_DIFFERENT


def test_the_singleton_roster_is_closed_and_explicit():
    """A class is a singleton because it is ENUMERATED, never because the
    project happens to hold one instance: one unowned custom list per side is
    not thereby the same list."""
    assert ID.SINGLETON_OWNER_CLASSES == frozenset({"LangProject"})
    r = _resolve(S_CUSTOM, T_CUSTOM)
    assert r.same is False and r.basis == ID.OWNER_BASIS_DIFFERENT


@pytest.mark.parametrize("side", ["source", "target"])
def test_a_singleton_class_with_two_instances_on_one_side_is_not_the_same(side):
    src, tgt = _source_index(), _target_index()
    (src if side == "source" else tgt)[G_ABSENT] = _e("LangProject")
    r = ID.resolve_owner_identity(S_LP, T_LP, source_index=src, target_index=tgt)
    assert r.same is False
    assert "LangProject" in r.reason
    # ... and everything that hangs off it by an atomic chain goes with it
    chain = ID.resolve_owner_identity(S_LIST, T_LIST, source_index=src,
                                      target_index=tgt)
    assert chain.same is False


# ===========================================================================
# 3. THE PURE RULE -- unresolvable is a finding, refusal is neither
# ===========================================================================

@pytest.mark.parametrize("src,tgt", [(G_ABSENT, T_LEXDB), (S_LEXDB, G_ABSENT)])
def test_an_owner_absent_from_its_index_is_unresolvable_never_equal(src, tgt):
    r = _resolve(src, tgt)
    assert r.same is False and r.basis == ID.OWNER_BASIS_UNRESOLVABLE


def test_different_guids_with_no_index_are_unresolvable_never_equal():
    r = ID.resolve_owner_identity(S_LP, T_LP, source_index=None,
                                  target_index=None)
    assert r.same is False and r.basis == ID.OWNER_BASIS_UNRESOLVABLE


def test_a_missing_owner_guid_is_unresolvable():
    r = _resolve(None, T_LP)
    assert r.same is False and r.basis == ID.OWNER_BASIS_UNRESOLVABLE


def test_an_atomic_chain_through_an_unresolvable_ancestor_is_unresolvable():
    src = _source_index()
    del src[S_LP]                       # LexDb's owner cannot be looked up
    r = ID.resolve_owner_identity(S_LIST, T_LIST, source_index=src,
                                  target_index=_target_index())
    assert r.same is False and r.basis == ID.OWNER_BASIS_UNRESOLVABLE


def test_a_roster_class_owner_with_no_remap_record_is_refused():
    """FR-085 forbids falling back to anything but the remap record, so the
    answer is neither "same" nor "different"."""
    r = _resolve(S_POS, T_POS, roster=ROSTER, remap_record=None)
    assert r.same is None and r.refused
    assert r.basis == ID.OWNER_BASIS_REFUSED
    assert r.reason == ID.OWNER_REFUSED_NO_REMAP_RECORD
    assert "FR-085" in r.reason


def test_a_refusal_further_up_an_atomic_chain_propagates_as_a_refusal():
    """FsFeatStruc in the atomic ``PartOfSpeech.DefaultFeatures``: whether the
    two feature structures are the same turns on whether the two parts of
    speech are, and that question is refused."""
    r = _resolve(S_FEAT, T_FEAT, roster=ROSTER, remap_record=None)
    assert r.same is None and r.reason == ID.OWNER_REFUSED_NO_REMAP_RECORD
    remap = _Remap({("PartOfSpeech", S_POS): T_POS})
    ok = _resolve(S_FEAT, T_FEAT, roster=ROSTER, remap_record=remap)
    assert ok.same is True and ok.basis == ID.OWNER_BASIS_ATOMIC_CHAIN


def test_an_ownership_cycle_is_unresolvable_not_an_infinite_loop():
    src = {S_LIST: _e("A", S_USAGE, "F", "OwningAtom"),
           S_USAGE: _e("A", S_LIST, "F", "OwningAtom")}
    tgt = {T_LIST: _e("A", T_USAGE, "F", "OwningAtom"),
           T_USAGE: _e("A", T_LIST, "F", "OwningAtom")}
    r = ID.resolve_owner_identity(S_LIST, T_LIST, source_index=src,
                                  target_index=tgt)
    assert r.same is False and r.basis == ID.OWNER_BASIS_UNRESOLVABLE


def test_a_runaway_chain_is_unresolvable():
    depth = ID.OWNER_CHAIN_MAX_DEPTH + 5
    src = {_g(0x1000): _e("LangProject")}
    tgt = {_g(0x2000): _e("LangProject")}
    for i in range(1, depth):
        src[_g(0x1000 + i)] = _e("N", _g(0x1000 + i - 1), "F", "OwningAtom")
        tgt[_g(0x2000 + i)] = _e("N", _g(0x2000 + i - 1), "F", "OwningAtom")
    r = ID.resolve_owner_identity(_g(0x1000 + depth - 1), _g(0x2000 + depth - 1),
                                  source_index=src, target_index=tgt)
    assert r.same is False and r.basis == ID.OWNER_BASIS_UNRESOLVABLE
    shallow = ID.resolve_owner_identity(_g(0x1003), _g(0x2003),
                                        source_index=src, target_index=tgt)
    assert shallow.same is True


def test_a_shared_memo_gives_the_same_answers():
    memo: dict = {}
    for src, tgt in ((S_LIST, T_LIST), (S_LEXDB, T_LEXDB), (S_ENTRY_A, T_ENTRY_B),
                     (S_LIST, T_LIST)):
        plain = _resolve(src, tgt)
        memoed = _resolve(src, tgt, memo=memo)
        assert (plain.same, plain.basis) == (memoed.same, memoed.basis)
    assert memo


# ===========================================================================
# 4. THE FIELD RULE -- ``compare_field`` on a DerivedPlacement pair
# ===========================================================================

def _resolver(roster=None, remap_record=None):
    src, tgt = _source_index(), _target_index()
    return lambda s, t: ID.resolve_owner_identity(
        s, t, source_index=src, target_index=tgt, roster=roster,
        remap_record=remap_record)


def _cmp(src, tgt, **kw):
    kw.setdefault("ws_mapping", compare.build_writing_system_mapping(["en"], ["en"]))
    return FP.compare_field("LexSense", PLACEMENT, src, tgt,
                            field_type="DerivedPlacement", **kw)


def _pl(owner, field):
    return {"owner": owner, "field": field}


@pytest.mark.parametrize("src_owner,tgt_owner,field,basis", [
    (G_SHARED_ENTRY, G_SHARED_ENTRY, "Senses", ID.OWNER_BASIS_IDENTITY),
    (S_LP, T_LP, "AnthroList", ID.OWNER_BASIS_SINGLETON),
    (S_LEXDB, T_LEXDB, "Entries", ID.OWNER_BASIS_ATOMIC_CHAIN),
    (S_LIST, T_LIST, "Possibilities", ID.OWNER_BASIS_ATOMIC_CHAIN),
])
def test_each_identity_path_compares_equal_at_the_field(src_owner, tgt_owner,
                                                        field, basis):
    r = _cmp(_pl(src_owner, field), _pl(tgt_owner, field),
             owner_resolver=_resolver())
    assert r.performed and r.verdict == compare.EQUAL and not r.is_finding
    assert r.rule == FP.RULE_STRUCTURE
    assert r.detail == {"owner_basis": basis}


def test_the_natural_key_path_compares_equal_at_the_field():
    remap = _Remap({("PartOfSpeech", S_POS): T_POS})
    r = _cmp(_pl(S_POS, "SubPossibilities"), _pl(T_POS, "SubPossibilities"),
             owner_resolver=_resolver(ROSTER, remap))
    assert r.verdict == compare.EQUAL
    assert r.detail == {"owner_basis": ID.OWNER_BASIS_NATURAL_KEY}


def test_a_reparented_object_is_a_finding_at_the_field():
    r = _cmp(_pl(S_ENTRY_A, "Senses"), _pl(T_ENTRY_B, "Senses"),
             owner_resolver=_resolver())
    assert r.is_finding and r.verdict == compare.DISTORTED
    assert r.rule == FP.RULE_STRUCTURE and r.subtype == compare.SUB_CONTENT
    assert r.detail["owner_basis"] == ID.OWNER_BASIS_DIFFERENT
    assert r.detail["owner_reason"]


def test_the_same_owner_in_a_different_owning_field_is_a_finding():
    """Same owner by identity (an atomic chain), different owning field: the
    object moved within its owner."""
    r = _cmp(_pl(S_LEXDB, "Entries"), _pl(T_LEXDB, "Appendixes"),
             owner_resolver=_resolver())
    assert r.is_finding and r.verdict == compare.DISTORTED
    assert r.detail["owner_basis"] == FP.PLACEMENT_FIELD_DIFFERS
    same_guid = _cmp(_pl(G_SHARED_ENTRY, "Senses"), _pl(G_SHARED_ENTRY, "X"),
                     owner_resolver=_resolver())
    assert same_guid.is_finding


def test_an_unresolvable_owner_is_a_finding_at_the_field():
    r = _cmp(_pl(G_ABSENT, "Senses"), _pl(T_ENTRY_A, "Senses"),
             owner_resolver=_resolver())
    assert r.is_finding
    assert r.detail["owner_basis"] == ID.OWNER_BASIS_UNRESOLVABLE
    assert r.detail["owner_reason"]


def test_a_roster_owner_with_no_remap_record_is_refused_at_the_field():
    r = _cmp(_pl(S_POS, "SubPossibilities"), _pl(T_POS, "SubPossibilities"),
             owner_resolver=_resolver(ROSTER, None))
    assert r.performed is False and r.verdict == ""
    assert not r.is_finding
    assert r.rule == FP.RULE_STRUCTURE
    assert r.reason == ID.OWNER_REFUSED_NO_REMAP_RECORD


def test_a_different_field_is_a_finding_even_when_the_owner_would_be_refused():
    r = _cmp(_pl(S_POS, "SubPossibilities"), _pl(T_POS, "Other"),
             owner_resolver=_resolver(ROSTER, None))
    assert r.performed and r.is_finding


def test_the_legacy_call_with_no_resolver_keeps_the_verbatim_behaviour():
    """No owner resolver (a unit caller): equal GUID + equal field is EQUAL,
    anything else is a finding -- different GUIDs are UNRESOLVABLE there, and
    unresolvable is never silently equal."""
    assert _cmp(_pl(S_LP, "F"), _pl(S_LP, "F")).verdict == compare.EQUAL
    diff = _cmp(_pl(S_LP, "F"), _pl(T_LP, "F"))
    assert diff.is_finding
    assert diff.detail["owner_basis"] == ID.OWNER_BASIS_UNRESOLVABLE
    assert _cmp(_pl(S_LP, "F"), _pl(S_LP, "G")).is_finding


def test_an_owned_source_against_an_unowned_target_is_still_a_finding():
    r = _cmp(_pl(S_LEXDB, "Entries"), None, owner_resolver=_resolver())
    assert r.is_finding
    both = _cmp(None, None, owner_resolver=_resolver())
    assert both.verdict == compare.EQUAL


def test_a_placement_with_no_owner_guid_is_a_finding():
    r = _cmp({"field": "Senses"}, _pl(T_ENTRY_A, "Senses"),
             owner_resolver=_resolver())
    assert r.is_finding
    assert r.detail["owner_basis"] == ID.OWNER_BASIS_UNRESOLVABLE


def test_a_placement_key_the_rule_does_not_know_is_never_silently_ignored():
    """The reader emits exactly ``owner`` and ``field``. Anything else that
    differs is a difference the owner rule did not judge -- a finding."""
    src = dict(_pl(S_LEXDB, "Entries"), ord=1)
    tgt = dict(_pl(T_LEXDB, "Entries"), ord=2)
    r = _cmp(src, tgt, owner_resolver=_resolver())
    assert r.is_finding
    assert r.detail["owner_basis"] == FP.PLACEMENT_KEYS_DIFFER
    same = _cmp(src, dict(tgt, ord=1), owner_resolver=_resolver())
    assert same.verdict == compare.EQUAL


# ===========================================================================
# 5. THROUGH ``FieldPlaneComparator.payload_equal``
# ===========================================================================

def _census(values):
    cov = SimpleNamespace(field_types={PLACEMENT: "DerivedPlacement",
                                       "Name": "MultiUnicode"})
    return SimpleNamespace(values=values, coverage={c: cov for c in values})


def _comparator(source_values, target_values, *, sides=True, **kw):
    kw.setdefault("ws_mapping", compare.build_writing_system_mapping(["en"], ["en"]))
    kw.setdefault("target_ws_tags", ("en",))
    if sides:
        kw.setdefault("source_side", FP.FieldPlaneSide(
            project="source", owner_index=_source_index()))
        kw.setdefault("target_side", FP.FieldPlaneSide(
            project="target", owner_index=_target_index()))
    return FP.FieldPlaneComparator(source_census=_census(source_values),
                                   target_census=_census(target_values), **kw)


def _obj(owner, field, name="x"):
    return {PLACEMENT: _pl(owner, field), "Name": {"en": name}}


def test_a_pair_differing_only_in_an_atomic_chain_owner_guid_is_payload_equal():
    comp = _comparator(
        {"LexEntry": {G_CHILD: _obj(S_LEXDB, "Entries")}},
        {"LexEntry": {G_CHILD: _obj(T_LEXDB, "Entries")}})
    assert comp.payload_equal("LexEntry", G_CHILD, G_CHILD) is True
    assert comp.value_findings() == []
    block = comp.comparisons_block()
    assert block["owner_placement"]["comparisons"] == 1
    assert block["owner_placement"]["by_basis"] == {
        ID.OWNER_BASIS_ATOMIC_CHAIN: 1}
    assert block["per_class"]["LexEntry"]["fields"][PLACEMENT] == {
        "performed": 1, "findings": 0, "refused": 0}


def test_a_pair_differing_only_in_a_singleton_owner_guid_is_payload_equal():
    comp = _comparator(
        {"CmPossibilityList": {G_CHILD: _obj(S_LP, "AnthroList")}},
        {"CmPossibilityList": {G_CHILD: _obj(T_LP, "AnthroList")}})
    assert comp.payload_equal("CmPossibilityList", G_CHILD, G_CHILD) is True
    assert comp.comparisons_block()["owner_placement"]["by_basis"] == {
        ID.OWNER_BASIS_SINGLETON: 1}


def test_a_reparented_pair_is_payload_unequal_and_its_finding_is_published():
    comp = _comparator(
        {"LexSense": {G_CHILD: _obj(S_ENTRY_A, "Senses")}},
        {"LexSense": {G_CHILD: _obj(T_ENTRY_B, "Senses")}},
        category_for=lambda cls: ("senses",))
    assert comp.payload_equal("LexSense", G_CHILD, G_CHILD) is False
    rows = comp.value_findings()
    assert len(rows) == 1
    row = rows[0]
    assert row["class"] == "LexSense" and row["field"] == PLACEMENT
    assert row["guid"] == G_CHILD and row["kind"] == FP.RULE_STRUCTURE
    assert row["verdict"] == compare.DISTORTED
    assert row["subtype"] == compare.SUB_CONTENT
    assert row["source_value"] == _pl(S_ENTRY_A, "Senses")
    assert row["target_value"] == _pl(T_ENTRY_B, "Senses")
    assert row["detail"]["owner_basis"] == ID.OWNER_BASIS_DIFFERENT
    assert row["detail"]["owner_reason"]
    block = comp.comparisons_block()
    assert block["owner_placement"]["by_basis"] == {ID.OWNER_BASIS_DIFFERENT: 1}
    assert block["totals"]["findings"] == 1


def test_an_unresolvable_owner_is_payload_unequal_through_the_comparator():
    comp = _comparator(
        {"LexSense": {G_CHILD: _obj(G_ABSENT, "Senses")}},
        {"LexSense": {G_CHILD: _obj(T_ENTRY_A, "Senses")}})
    assert comp.payload_equal("LexSense", G_CHILD, G_CHILD) is False
    assert comp.value_findings()[0]["detail"]["owner_basis"] == (
        ID.OWNER_BASIS_UNRESOLVABLE)


def test_a_refused_owner_is_counted_as_refused_not_as_a_pass_or_a_finding():
    comp = _comparator(
        {"PartOfSpeech": {G_CHILD: _obj(S_POS, "SubPossibilities")}},
        {"PartOfSpeech": {G_CHILD: _obj(T_POS, "SubPossibilities")}},
        natural_key_roster=_Roster("ReversalIndex", "PartOfSpeech"))
    # ``Name`` is a MultiUnicode the roster class's own fields may compare;
    # only the placement is refused, so the object is still compared.
    assert comp.payload_equal("PartOfSpeech", G_CHILD, G_CHILD) is True
    counters = comp.comparisons_block()["per_class"]["PartOfSpeech"]
    assert counters["fields"][PLACEMENT] == {
        "performed": 0, "findings": 0, "refused": 1}
    assert counters["refusal_reasons"] == {ID.OWNER_REFUSED_NO_REMAP_RECORD: 1}
    assert comp.value_findings() == []
    assert comp.comparisons_block()["owner_placement"]["by_basis"] == {
        ID.OWNER_BASIS_REFUSED: 1}


def test_an_object_whose_only_field_is_a_refused_placement_is_never_compared():
    """The three-valued contract: a refusal alone is ``None`` (unverified),
    never ``True``."""
    only = {PLACEMENT: _pl(S_POS, "SubPossibilities")}
    other = {PLACEMENT: _pl(T_POS, "SubPossibilities")}
    comp = _comparator({"PartOfSpeech": {G_CHILD: only}},
                       {"PartOfSpeech": {G_CHILD: other}},
                       natural_key_roster=ROSTER)
    assert comp.payload_equal("PartOfSpeech", G_CHILD, G_CHILD) is None


def test_the_comparator_resolves_a_natural_key_owner_through_its_remap_record():
    comp = _comparator(
        {"PartOfSpeech": {G_CHILD: _obj(S_POS, "SubPossibilities")}},
        {"PartOfSpeech": {G_CHILD: _obj(T_POS, "SubPossibilities")}},
        natural_key_roster=ROSTER,
        remap_record=_Remap({("PartOfSpeech", S_POS): T_POS}))
    assert comp.payload_equal("PartOfSpeech", G_CHILD, G_CHILD) is True
    assert comp.comparisons_block()["owner_placement"]["by_basis"] == {
        ID.OWNER_BASIS_NATURAL_KEY: 1}


def test_the_indexes_may_be_passed_explicitly_without_sides():
    comp = _comparator(
        {"LexEntry": {G_CHILD: _obj(S_LEXDB, "Entries")}},
        {"LexEntry": {G_CHILD: _obj(T_LEXDB, "Entries")}},
        sides=False, source_owner_index=_source_index(),
        target_owner_index=_target_index())
    assert comp.payload_equal("LexEntry", G_CHILD, G_CHILD) is True


def test_a_comparator_with_no_index_keeps_the_legacy_behaviour():
    """No sides and no indexes (the unit callers, the negative controls):
    different owner GUIDs are unresolvable -> a finding; equal ones pass."""
    comp = _comparator(
        {"LexEntry": {G_CHILD: _obj(S_LEXDB, "Entries"),
                      G_CHILD_2: _obj(S_LEXDB, "Entries")}},
        {"LexEntry": {G_CHILD: _obj(T_LEXDB, "Entries"),
                      G_CHILD_2: _obj(S_LEXDB, "Entries")}},
        sides=False)
    assert comp.payload_equal("LexEntry", G_CHILD, G_CHILD) is False
    assert comp.payload_equal("LexEntry", G_CHILD_2, G_CHILD_2) is True
    assert comp.comparisons_block()["owner_placement"]["by_basis"] == {
        ID.OWNER_BASIS_UNRESOLVABLE: 1, ID.OWNER_BASIS_IDENTITY: 1}


def test_every_placement_comparison_is_counted_under_exactly_one_basis():
    """Unowned pairs never reach the owner rule; they are still counted, in
    their own bucket, so ``by_basis`` always sums to ``comparisons``."""
    comp = _comparator(
        {"LexEntry": {G_CHILD: {PLACEMENT: None, "Name": {"en": "x"}},
                      G_CHILD_2: _obj(S_LEXDB, "Entries"),
                      G_CHILD_3: _obj(S_LEXDB, "Entries")}},
        {"LexEntry": {G_CHILD: {PLACEMENT: None, "Name": {"en": "x"}},
                      G_CHILD_2: _obj(T_LEXDB, "Entries"),
                      G_CHILD_3: _obj(T_LEXDB, "Other")}})
    for g in (G_CHILD, G_CHILD_2, G_CHILD_3):
        comp.payload_equal("LexEntry", g, g)
    block = comp.comparisons_block()["owner_placement"]
    assert block["by_basis"] == {
        FP.PLACEMENT_NOT_OWNED: 1, ID.OWNER_BASIS_ATOMIC_CHAIN: 1,
        FP.PLACEMENT_FIELD_DIFFERS: 1}
    assert block["comparisons"] == sum(block["by_basis"].values()) == 3
    assert block["distinct_owner_pairs"] == 1


def test_the_owner_is_resolved_once_per_owner_pair_not_once_per_child(monkeypatch):
    """Thousands of children share one owner: the resolution is memoized per
    (source owner, target owner), and every child is still COUNTED."""
    calls = []
    real = FP.resolve_owner_identity

    def counting(src, tgt, **kw):
        calls.append((src, tgt))
        return real(src, tgt, **kw)

    monkeypatch.setattr(FP, "resolve_owner_identity", counting)
    kids = (G_CHILD, G_CHILD_2, G_CHILD_3)
    comp = _comparator(
        {"LexEntry": {g: _obj(S_LEXDB, "Entries") for g in kids}},
        {"LexEntry": {g: _obj(T_LEXDB, "Entries") for g in kids}})
    for g in kids:
        assert comp.payload_equal("LexEntry", g, g) is True
    assert calls == [(S_LEXDB, T_LEXDB)]
    assert comp.comparisons_block()["owner_placement"]["by_basis"] == {
        ID.OWNER_BASIS_ATOMIC_CHAIN: 3}


def test_the_owner_placement_block_survives_the_serializability_check():
    from debug.fullsweep import artifact as A
    comp = _comparator(
        {"LexSense": {G_CHILD: _obj(S_ENTRY_A, "Senses")}},
        {"LexSense": {G_CHILD: _obj(T_ENTRY_B, "Senses")}})
    comp.payload_equal("LexSense", G_CHILD, G_CHILD)
    A.assert_artifact_json_serializable("comparisons", comp.comparisons_block())
    A.assert_artifact_json_serializable("findings", comp.value_findings())


# ===========================================================================
# 6. THE GATHER BUILDS THE OWNER INDEX (fake project, fake reader)
# ===========================================================================

class _Proj:
    class WritingSystems:
        @staticmethod
        def GetAll():
            return [SimpleNamespace(Id="en", Handle=1)]

    def GetDefaultVernacularWS(self):
        return ("en", "English")

    def GetDefaultAnalysisWS(self):
        return ("en", "English")


class _Schema:
    def field_types(self):
        return {"Name": "MultiUnicode"}

    def custom_fields(self):
        return ()


def _divergent_roster():
    from debug.fullsweep.census import load_expected_divergent
    return load_expected_divergent(
        _REPO / "specs" / "035-fullsweep-fidelity" / "contracts"
        / "expected-divergent.json")


class _Reader:
    """``field_source`` / ``schema`` as the other gather fakes have them, plus
    the STRUCTURAL ``owner_structure`` the index is built from. Records which
    classes had their FIELDS read, so R7 can be asserted."""

    def __init__(self, structure, raising=()):
        self._structure = structure
        self._raising = set(raising)
        self.field_classes: list = []
        self.structure_classes: list = []
        self.reads = 0

    def schema(self, cls):
        return _Schema()

    def field_source(self, cls, guid):
        self.field_classes.append(cls)
        self.reads += 1
        model = {"Name"} | set(_divergent_roster().excluded_for(cls))
        return frozenset(model), {
            f: ({"en": "x"} if f == "Name" else None) for f in model}

    def owner_structure(self, cls, guid):
        self.structure_classes.append(cls)
        if guid in self._raising:
            raise RuntimeError("owner of %s cannot be read" % guid)
        return self._structure[guid]


def _gather(monkeypatch, objects, reader, **kw):
    monkeypatch.setattr(FP, "_enumerate_objects", lambda _p, _n: (objects, {}))
    return FP.gather_field_plane_side(
        "Any Project", roster=_divergent_roster(),
        open_project=lambda _n: (_Proj(), lambda: None),
        reader_factory=lambda _p: reader, **kw)


OBJECTS = {"LangProject": [S_LP], "LexDb": [S_LEXDB],
           "CmPossibilityList": [S_LIST], "PartOfSpeech": [S_POS]}
STRUCTURE = {
    S_LP: (None, None, None),
    S_LEXDB: (S_LP, "LexDb", "OwningAtom"),
    S_LIST: (S_LEXDB, "SenseTypes", "OwningAtom"),
    S_POS: (S_LIST, "Possibilities", "OwningSequence"),
}


def test_the_gather_builds_an_owner_index_over_every_object(monkeypatch):
    reader = _Reader(STRUCTURE)
    side = _gather(monkeypatch, OBJECTS, reader, classes=("PartOfSpeech",))
    assert side.owner_index == {
        S_LP: _e("LangProject"),
        S_LEXDB: _e("LexDb", S_LP, "LexDb", "OwningAtom"),
        S_LIST: _e("CmPossibilityList", S_LEXDB, "SenseTypes", "OwningAtom"),
        S_POS: _e("PartOfSpeech", S_LIST, "Possibilities", "OwningSequence"),
    }
    assert side.cost["owner_index_objects"] == 4
    assert side.cost["owner_index_unread"] == 0


def test_the_owner_index_reads_no_field_of_an_out_of_scope_class(monkeypatch):
    """R7: an OUT class is listed, not compared. The index covers LangProject
    and LexDb STRUCTURALLY (class, owner, owning field) while their fields are
    never read and they never enter the census."""
    reader = _Reader(STRUCTURE)
    side = _gather(monkeypatch, OBJECTS, reader, classes=("PartOfSpeech",))
    assert set(reader.field_classes) == {"PartOfSpeech"}
    assert set(side.census.values) == {"PartOfSpeech"}
    assert set(reader.structure_classes) == set(OBJECTS)
    assert side.cost["field_reads"] == reader.reads == 1


def test_an_object_whose_owner_cannot_be_read_is_left_out_and_counted(monkeypatch):
    reader = _Reader(STRUCTURE, raising={S_LEXDB})
    side = _gather(monkeypatch, OBJECTS, reader, classes=("PartOfSpeech",))
    assert S_LEXDB not in side.owner_index
    assert set(side.owner_index) == {S_LP, S_LIST, S_POS}
    assert side.cost["owner_index_objects"] == 3
    assert side.cost["owner_index_unread"] == 1
    assert "cannot be read" in side.cost["owner_index_unread_example"]
    # ... and what hangs off it is then UNRESOLVABLE (a finding), never equal
    r = ID.resolve_owner_identity(S_LIST, T_LIST, source_index=side.owner_index,
                                  target_index=_target_index())
    assert r.same is False and r.basis == ID.OWNER_BASIS_UNRESOLVABLE


def test_the_owner_index_is_not_capped_by_the_object_cap(monkeypatch):
    objects = dict(OBJECTS, PartOfSpeech=[S_POS, S_FEAT])
    structure = dict(STRUCTURE)
    structure[S_FEAT] = (S_LIST, "Possibilities", "OwningSequence")
    reader = _Reader(structure)
    side = _gather(monkeypatch, objects, reader, classes=("PartOfSpeech",),
                   max_objects_per_class=1)
    assert side.cost["objects_read"] == 1
    assert side.cost["owner_index_objects"] == 5


def test_a_reader_with_no_structural_read_leaves_every_object_out(monkeypatch):
    """An older reader fake: the gather must not fail, and must SAY that no
    owner could be indexed rather than leave an empty index unexplained."""
    reader = SimpleNamespace(
        schema=lambda cls: _Schema(), reads=0,
        field_source=_Reader(STRUCTURE).field_source)
    side = _gather(monkeypatch, OBJECTS, reader, classes=("PartOfSpeech",))
    assert side.owner_index == {}
    assert side.cost["owner_index_objects"] == 0
    assert side.cost["owner_index_unread"] == 4
    assert side.cost["owner_index_unread_example"]


def test_the_gathered_indexes_feed_the_comparator_end_to_end(monkeypatch):
    """Two gathered sides -> a comparator built from them -> a child of the
    (differently-GUIDed) list compares equal on its placement."""
    src_reader = _Reader(STRUCTURE)
    source_side = _gather(monkeypatch, OBJECTS, src_reader,
                          classes=("PartOfSpeech",))
    tgt_objects = {"LangProject": [T_LP], "LexDb": [T_LEXDB],
                   "CmPossibilityList": [T_LIST], "PartOfSpeech": [S_POS]}
    tgt_structure = {
        T_LP: (None, None, None),
        T_LEXDB: (T_LP, "LexDb", "OwningAtom"),
        T_LIST: (T_LEXDB, "SenseTypes", "OwningAtom"),
        S_POS: (T_LIST, "Possibilities", "OwningSequence"),
    }
    target_side = _gather(monkeypatch, tgt_objects, _Reader(tgt_structure),
                          classes=("PartOfSpeech",))
    comp = FP.FieldPlaneComparator(
        source_census=_census(
            {"PartOfSpeech": {S_POS: _obj(S_LIST, "Possibilities")}}),
        target_census=_census(
            {"PartOfSpeech": {S_POS: _obj(T_LIST, "Possibilities")}}),
        ws_mapping=compare.build_writing_system_mapping(["en"], ["en"]),
        target_ws_tags=("en",), source_side=source_side,
        target_side=target_side)
    assert comp.payload_equal("PartOfSpeech", S_POS, S_POS) is True
    block = comp.comparisons_block()["owner_placement"]
    assert block["by_basis"] == {ID.OWNER_BASIS_ATOMIC_CHAIN: 1}
    assert block["source_index_objects"] == 4
    assert block["target_index_objects"] == 4


# ===========================================================================
# 7. THE READER'S STRUCTURAL READ (fake metadata cache + data access)
# ===========================================================================

class _Mdc:
    def __init__(self, classes):
        # classes: {name: [(flid, field name, type code)]}
        self._clid = {n: 100 + i for i, n in enumerate(classes)}
        self._fields = {self._clid[n]: [f[0] for f in fs]
                        for n, fs in classes.items()}
        self._meta = {f[0]: f[1:] for fs in classes.values() for f in fs}

    def GetClassId(self, name):
        return self._clid[name]

    def GetFields(self, clid, _inc, _flt):
        return self._fields[clid]

    def get_IsVirtual(self, flid):
        return False

    def GetFieldName(self, flid):
        return self._meta[flid][0]

    def GetFieldType(self, flid):
        return self._meta[flid][1]

    def IsCustom(self, flid):
        return False


class _StructuralOnlySda:
    """Answers ONLY the owner (flid 103) and OwningFlid reads. Any other read
    is a payload read of the class, which the structural index must never
    make (R7) -- so it raises."""

    def __init__(self, store, owning_flid_flid=104):
        self.store = store
        self._allowed = {103, owning_flid_flid}

    def get_ObjectProp(self, hvo, flid):
        assert flid == 103, "payload read of flid %d" % flid
        return self.store.get((hvo, flid), 0)

    def get_IntProp(self, hvo, flid):
        assert flid in self._allowed, "payload read of flid %d" % flid
        return self.store.get((hvo, flid), 0)

    def __getattr__(self, name):
        raise AssertionError("the owner index must not call %s" % name)


BASE = [(101, "Guid", FR.CPT_GUID), (102, "ClassID", FR.CPT_INTEGER),
        (104, "OwningFlid", FR.CPT_INTEGER), (105, "OwnOrd", FR.CPT_INTEGER)]
READER_CLASSES = {
    "LangProject": BASE + [(6001, "LexDb", FR.CPT_OWNING_ATOM),
                           (6002, "Odd", 3)],          # Numeric: schema() raises
    "LexDb": BASE + [(5005, "Entries", FR.CPT_OWNING_COLLECTION),
                     (5006, "Name", FR.CPT_MULTIUNICODE)],
    "LexEntry": BASE + [(5002, "Senses", FR.CPT_OWNING_SEQUENCE)],
}


def _real_reader(store):
    guids = {1: S_LP, 2: S_LEXDB, 3: S_ENTRY_A}
    hvos = {v: k for k, v in guids.items()}
    return FR.FieldReader(
        _Mdc(READER_CLASSES), _StructuralOnlySda(store), type_filter_all=-1,
        handle_to_tag={}, guid_of_hvo=lambda h: guids[h],
        hvo_of_guid=lambda g: hvos[g], read_gendate=lambda hvo, name: None)


def test_owner_structure_is_owner_guid_owning_field_name_and_its_type():
    r = _real_reader({(2, 103): 1, (2, 104): 6001,
                      (3, 103): 2, (3, 104): 5005})
    assert r.owner_structure("LexDb", S_LEXDB) == (S_LP, "LexDb", "OwningAtom")
    assert r.owner_structure("LexEntry", S_ENTRY_A) == (
        S_LEXDB, "Entries", "OwningCollection")


def test_owner_structure_of_an_unowned_object_is_all_none():
    assert _real_reader({}).owner_structure("LangProject", S_LP) == (
        None, None, None)


def test_owner_structure_reads_no_payload_and_needs_no_readable_schema():
    """LangProject here carries a field type the reader refuses (so
    ``schema('LangProject')`` raises) and the data access rejects every read
    but the two structural ones -- the structural read still works, and
    counts no stored-field read."""
    r = _real_reader({(2, 103): 1, (2, 104): 6001})
    with pytest.raises(FR.UnknownCellarTypeError):
        r.schema("LangProject")
    assert r.owner_structure("LangProject", S_LP) == (None, None, None)
    assert r.owner_structure("LexDb", S_LEXDB) == (S_LP, "LexDb", "OwningAtom")
    assert r.reads == 0


def test_an_owning_field_of_an_unmeasured_type_has_no_type_name():
    """Then the atomic-chain rule cannot fire for it: not the same, a
    finding -- never a guess."""
    r = _real_reader({(2, 103): 1, (2, 104): 6002})
    assert r.owner_structure("LexDb", S_LEXDB) == (S_LP, "Odd", None)


def test_the_real_reader_drives_the_gathers_index(monkeypatch):
    reader = _real_reader({(2, 103): 1, (2, 104): 6001,
                           (3, 103): 2, (3, 104): 5005})
    objects = {"LangProject": [S_LP], "LexDb": [S_LEXDB],
               "LexEntry": [S_ENTRY_A]}
    side = _gather(monkeypatch, objects, reader, classes=())
    assert side.owner_index == {
        S_LP: _e("LangProject"),
        S_LEXDB: _e("LexDb", S_LP, "LexDb", "OwningAtom"),
        S_ENTRY_A: _e("LexEntry", S_LEXDB, "Entries", "OwningCollection"),
    }
    assert side.cost["owner_index_unread"] == 0
    assert side.cost["field_reads"] == 0


# ===========================================================================
# QC cycle 23 follow-ups (P2-2, P2-3)
# ===========================================================================
def test_an_incomplete_index_never_yields_a_singleton_equal():
    """An object whose owner could not be read is absent from its index, so a
    second LangProject could hide there. The singleton basis must not answer."""
    r = _resolve(S_LP, T_LP, indexes_complete=False)
    assert r.same is False and r.basis == ID.OWNER_BASIS_UNRESOLVABLE
    chain = _resolve(S_LIST, T_LIST, indexes_complete=False)
    assert chain.same is False and chain.basis == ID.OWNER_BASIS_UNRESOLVABLE
    # a complete index still answers
    assert _resolve(S_LP, T_LP).same is True


def test_an_unstable_cyclic_answer_does_not_poison_a_shared_memo():
    memo: dict = {}
    src, tgt = _source_index(), _target_index()
    a, b = _g(0x7001), _g(0x7002)
    ta, tb = _g(0x8001), _g(0x8002)
    src[a] = _e("CmPossibilityList", b, "X", "OwningAtom")
    src[b] = _e("CmPossibilityList", a, "X", "OwningAtom")
    tgt[ta] = _e("CmPossibilityList", tb, "X", "OwningAtom")
    tgt[tb] = _e("CmPossibilityList", ta, "X", "OwningAtom")
    cyc = _resolve(a, ta, source_index=src, target_index=tgt, memo=memo)
    assert cyc.same is False and cyc.basis == ID.OWNER_BASIS_UNRESOLVABLE
    fresh = _resolve(S_LIST, T_LIST, source_index=src, target_index=tgt, memo=memo)
    alone = _resolve(S_LIST, T_LIST, source_index=src, target_index=tgt)
    assert (fresh.same, fresh.basis) == (alone.same, alone.basis) == (True, ID.OWNER_BASIS_ATOMIC_CHAIN)
