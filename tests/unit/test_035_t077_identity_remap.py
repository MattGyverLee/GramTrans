"""Feature 035 -- T077: the live identity-remap record for natural-key roster classes.

``build_field_plane`` used to pass ``remap_record=None``, so a roster class matched
by natural key could never be traced. These tests pin the record built from the
roster keys (ReversalIndex / ReversalIndexEntry / LexEntryInflType) and its three
consumers: ``distortion.extras``, the IDENTITY-SUBSTITUTION accounting bucket and
``identity.resolve_owner_identity`` (plus the field-plane link refusal).

Rules pinned: identity first; ``on_ambiguous_key`` = harness_error on BOTH sides;
roster classes only; a roster class the record does not COVER keeps the FR-085
refusal; no GUID or structural fallback.

NO FLEx project and NO LCM: every side is hand-built data.
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_ROOT), str(_ROOT / "tests" / "integration")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from debug import run_fullcopy_sweep as sweep  # noqa: E402
from debug.fullsweep import compare, distortion, fieldplane as FP  # noqa: E402
from debug.fullsweep import identity as I  # noqa: E402
from debug.fullsweep.moves import HarnessError  # noqa: E402

CONTRACTS = _ROOT / "specs" / "035-fullsweep-fidelity" / "contracts"

LEXDB, VLIST, CLIST = "lexdb", "vlist", "clist"
IDX = "idx-en"


def _roster():
    return I.NaturalKeyRoster.load(CONTRACTS)


def _owner(cls, owner=None, fld=None, ftype="OwningCollection"):
    return {"class": cls, "owner": owner, "field": fld, "field_type": ftype}


def _side(rie=None, leit=None, idx_guid=IDX, ws="en", extra_owner=None):
    """One side: an 'en' reversal index, its entries, and inflection types."""
    rie = rie or {}
    leit = leit or {}
    values = {
        "ReversalIndex": {idx_guid: {"WritingSystem": ws}},
        "ReversalIndexEntry": {g: {"ReversalForm": {"en": form}} for g, (form, _p) in rie.items()},
        "LexEntryInflType": {g: {"Name": {"en": name}} for g, (name, _p, _f) in leit.items()},
    }
    oi = {
        LEXDB: _owner("LexDb"),
        idx_guid: _owner("ReversalIndex", LEXDB, "ReversalIndexes"),
        VLIST: _owner("CmPossibilityList", LEXDB, "VariantEntryTypes", "OwningAtom"),
        CLIST: _owner("CmPossibilityList", LEXDB, "ComplexEntryTypes", "OwningAtom"),
    }
    for g, (_form, parent) in rie.items():
        oi[g] = _owner("ReversalIndexEntry", parent or idx_guid,
                       "Subentries" if parent else "Entries")
    for g, (_name, parent, fld) in leit.items():
        oi[g] = _owner("LexEntryInflType", parent, fld, "OwningSequence")
    oi.update(extra_owner or {})
    return I.RemapSide(values=values, owner_index=oi, default_analysis="en")


def _build(src, tgt):
    return I.build_identity_remap_record(_roster(), src, tgt)


# ---------------------------------------------------------------------------
# unique match
# ---------------------------------------------------------------------------

def test_unique_natural_key_match_is_recorded_for_a_recreated_top_level_entry():
    src = _side(rie={"s1": ("dog", None)})
    tgt = _side(rie={"t1": ("dog", None)}, idx_guid="other-idx")   # index GUID differs too
    rec = _build(src, tgt)
    assert rec.target_for("ReversalIndexEntry", "s1") == "t1"
    assert rec.source_for("ReversalIndexEntry", "t1") == "s1"
    assert rec.target_for("ReversalIndex", IDX) == "other-idx"
    assert rec.counts_by_class() == {"ReversalIndex": 1, "ReversalIndexEntry": 1}


def test_sub_entry_is_keyed_through_its_parents_natural_key():
    # both parent and child were recreated under new GUIDs
    src = _side(rie={"sp": ("run", None), "sc": ("run away", "sp")})
    tgt = _side(rie={"tp": ("run", None), "tc": ("run away", "tp"),
                     "tx": ("run away", None)})                    # same form, top level
    rec = _build(src, tgt)
    assert rec.target_for("ReversalIndexEntry", "sp") == "tp"
    assert rec.target_for("ReversalIndexEntry", "sc") == "tc"


def test_identity_is_first_and_identity_claimed_targets_are_not_candidates():
    src = _side(rie={"g": ("cat", None), "s2": ("cow", None)})
    tgt = _side(rie={"g": ("cat", None), "t2": ("cat", None)})
    rec = _build(src, tgt)
    assert rec.target_for("ReversalIndexEntry", "g") is None      # identity resolved
    assert rec.target_for("ReversalIndexEntry", "s2") is None     # no 'cow' in target
    assert rec.total() == 0


def test_empty_form_builds_no_key_and_matches_nothing():
    src = _side(rie={"s1": ("", None)})
    tgt = _side(rie={"t1": ("", None)})
    assert _build(src, tgt).target_for("ReversalIndexEntry", "s1") is None


def test_form_in_another_ws_than_the_index_is_not_a_key():
    src = _side(rie={"s1": ("chien", None)}, ws="fr")   # forms are stored under 'en'
    tgt = _side(rie={"t1": ("chien", None)}, ws="fr")
    assert _build(src, tgt).target_for("ReversalIndexEntry", "s1") is None


def test_leit_matches_by_name_within_variant_entry_types_only():
    src = _side(leit={"sp": ("Plural", VLIST, "Possibilities"),
                      "sh": ("Habitual", "sp", "SubPossibilities")})
    tgt = _side(leit={"tp": ("Plural", VLIST, "Possibilities"),
                      "th": ("Habitual", "tp", "SubPossibilities")})
    rec = _build(src, tgt)
    assert rec.target_for("LexEntryInflType", "sp") == "tp"
    assert rec.target_for("LexEntryInflType", "sh") == "th"


def test_leit_under_complex_entry_types_or_of_another_class_has_no_key():
    src = _side(leit={"s1": ("Plural", CLIST, "Possibilities")})
    tgt = _side(leit={"t1": ("Plural", CLIST, "Possibilities")})
    assert _build(src, tgt).target_for("LexEntryInflType", "s1") is None
    # a LexEntryType sibling of the same name is never a candidate
    src = _side(leit={"s1": ("Plural", VLIST, "Possibilities")})
    tgt = _side(leit={"t1": ("Plural", VLIST, "Possibilities")},
                extra_owner={"t1": _owner("LexEntryType", VLIST, "Possibilities")})
    assert _build(src, tgt).target_for("LexEntryInflType", "s1") is None


# ---------------------------------------------------------------------------
# ambiguous key -> harness error
# ---------------------------------------------------------------------------

def test_two_target_candidates_is_a_harness_error():
    src = _side(rie={"s1": ("dog", None)})
    tgt = _side(rie={"t1": ("dog", None), "t2": ("dog", None)})
    with pytest.raises(I.AmbiguousNaturalKey, match="ReversalIndexEntry"):
        _build(src, tgt)


def test_a_source_key_held_by_two_source_objects_is_a_harness_error():
    src = _side(rie={"s1": ("dog", None), "s2": ("dog", None)})
    tgt = _side(rie={"t1": ("dog", None)})
    with pytest.raises(I.AmbiguousNaturalKey, match="SOURCE"):
        _build(src, tgt)


def test_ambiguity_is_a_harness_error_class():
    assert issubclass(I.AmbiguousNaturalKey, HarnessError)


def test_conflicting_second_record_raises_and_same_pair_is_idempotent():
    rec = I.IdentityRemapRecord(roster=_roster())
    rec.record_substitution("ReversalIndexEntry", "s", "t", None)
    rec.record_substitution("ReversalIndexEntry", "s", "t", "again")
    assert rec.total() == 1
    with pytest.raises(I.AmbiguousNaturalKey):
        rec.record_substitution("ReversalIndexEntry", "s", "t2", None)


# ---------------------------------------------------------------------------
# roster classes only
# ---------------------------------------------------------------------------

def test_record_covers_only_the_keyed_roster_classes():
    rec = _build(_side(), _side())
    assert rec.covered_classes == frozenset(I.REMAP_KEYED_CLASSES)
    assert rec.covers("ReversalIndexEntry")
    assert not rec.covers("PartOfSpeech")      # on the roster, but not keyed here
    assert not rec.covers("LexEntry")          # not on the roster at all
    with pytest.raises(I.NaturalKeyBasisError):
        rec.record_substitution("LexEntry", "a", "b", None)


def test_uncovered_roster_owner_is_still_refused_not_read_as_different():
    rec = _build(_side(), _side())
    s_idx = {"sp": _owner("PartOfSpeech"), "x": _owner("LexSense", "sp", "f")}
    t_idx = {"tp": _owner("PartOfSpeech"), "x": _owner("LexSense", "tp", "f")}
    res = I.resolve_owner_identity("sp", "tp", source_index=s_idx, target_index=t_idx,
                                   roster=_roster(), remap_record=rec)
    assert res.refused


def test_uncovered_roster_class_link_is_still_refused_in_the_field_plane():
    rec = _build(_side(), _side())
    out = FP.compare_field("PartOfSpeech", "SomeRef",
                           "11111111-1111-1111-1111-111111111111",
                           "22222222-2222-2222-2222-222222222222",
                           ws_mapping=None, natural_key_roster=_roster(),
                           remap_record=rec)
    assert out.performed is False
    assert out.reason == FP.NOT_COMPARED_NO_REMAP_RECORD


# ---------------------------------------------------------------------------
# consumers
# ---------------------------------------------------------------------------

def test_owner_placement_resolves_through_the_record():
    src = _side(rie={"sp": ("run", None), "sc": ("run away", "sp")})
    tgt = _side(rie={"tp": ("run", None), "sc": ("run away", "tp")})   # child kept GUID
    rec = _build(src, tgt)
    res = I.resolve_owner_identity("sp", "tp", source_index=src.owner_index,
                                   target_index=tgt.owner_index,
                                   roster=_roster(), remap_record=rec)
    assert res.same is True and res.basis == I.OWNER_BASIS_NATURAL_KEY


def test_link_on_a_covered_class_resolves_its_referent_through_the_record():
    rec = I.IdentityRemapRecord(roster=_roster(),
                                covered_classes=frozenset(I.REMAP_KEYED_CLASSES))
    s_ref = "aaaaaaaa-0000-0000-0000-000000000001"
    t_ref = "bbbbbbbb-0000-0000-0000-000000000001"
    rec.record_substitution("ReversalIndexEntry", s_ref, t_ref, None)
    # the link's owner is a LexEntryInflType; its referent is an RIE
    res = compare.classify_link(class_name="LexEntryInflType", field_name="X",
                                source_referent=s_ref, target_referent=t_ref,
                                natural_key_roster=_roster(), remap_record=rec)
    assert res.verdict == compare.LINK_RESOLVED


def test_extras_trace_a_recreated_object_through_the_record():
    rec = _build(_side(rie={"s1": ("dog", None)}), _side(rie={"t1": ("dog", None)}))
    records = distortion.extras(
        source_census={"ReversalIndexEntry": {"s1"}},
        target_before={}, target_after={"ReversalIndexEntry": {"t1", "t9"}},
        remap_record=rec)
    by = {r["id"]: r for r in records}
    assert by["t1"]["traceable_to_source"] is True
    assert by["t1"]["traced_via"] == "identity-remap"
    assert by["t1"]["remap_source_id"] == "s1"
    assert by["t9"]["traceable_to_source"] is False
    summary = distortion.extras_summary(records)
    assert summary["untraceable"] == 1
    assert summary["traced_via_identity_remap"] == 1


def test_accounting_counts_identity_substitution_once_per_object():
    rec = _build(_side(rie={"s1": ("dog", None)}), _side(rie={"t1": ("dog", None)}))
    acc = compare.reconcile_objects(
        {"ReversalIndexEntry": {"s1"}, "LexEntry": {"e1"}},
        {}, {"ReversalIndexEntry": {"t1"}, "LexEntry": {"e1"}},
        project="T077", payload_equal=lambda c, s, t: True,
        roster=_roster(), remap=rec, natural_key_lookup=sweep.remap_lookup(rec))
    assert acc.counts()[compare.BUCKET_IDENTITY_SUBSTITUTION] == 1
    assert rec.total() == 1                     # the walk did not double-record


def test_build_field_plane_propagates_an_ambiguous_key(monkeypatch):
    """on_ambiguous_key = harness_error: NOT swallowed into an unmeasured plane."""
    def side_from(rs, name):
        return FP.FieldPlaneSide(
            project=name, census=SimpleNamespace(values=rs.values),
            owner_index=rs.owner_index, default_analysis="en")
    src = _side(rie={"s1": ("dog", None)})
    tgt = _side(rie={"t1": ("dog", None), "t2": ("dog", None)})
    sides = {"S": side_from(src, "S"), "T": side_from(tgt, "T")}
    art = SimpleNamespace(errors=[], field_plane=None, writing_system_mapping=None)
    with pytest.raises(I.AmbiguousNaturalKey):
        sweep.build_field_plane(
            art, source_name="S", target_name="T", contracts_dir=CONTRACTS,
            gather_side=lambda name, **kw: sides[name],
            ws_mapping_mode=sweep.WS_MODE_FULL, max_objects_per_class=None,
            natural_key_roster=_roster())
    assert "AmbiguousNaturalKey" in art.field_plane["error"]
