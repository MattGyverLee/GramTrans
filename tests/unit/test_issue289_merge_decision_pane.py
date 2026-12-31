"""Issue #289 — one merge decision for write and pane.

The pane renders ``conflict.decide_merge_write``; these tests pin that
the rendered ADDED/REMOVED outcomes are exactly the decision's writes
and deletions, that the empty-value definition is the writer's
(whitespace / ``"***"`` included), that ``ws_map``/SKIP context reaches
the decision, and that the entry/sense/allomorph lookups are shared.
Offline fakes only; no live FLEx in the VM.
"""
from __future__ import annotations

import pytest

from gramtrans.Lib import conflict, merge_preview
from gramtrans.Lib.conflict import (
    MergeWriteMode,
    decide_merge_write,
    is_empty_value,
)
from gramtrans.Lib.merge_preview import (
    MERGE_KEEP,
    OVERWRITE,
    SegmentKind,
    diff_props,
)


def _no_role(_wid):
    return None


def _kinds(result, field):
    fd = next(f for f in result.fields if f.field_name == field)
    return [(s.text, s.kind) for s in fd.segments]


# ---------------------------------------------------------------------------
# The decision itself: taxonomy is explicit, "merge" alone is ambiguous
# ---------------------------------------------------------------------------

def test_bare_merge_mode_is_rejected_as_ambiguous():
    with pytest.raises(ValueError):
        decide_merge_write({"A": "x"}, {"A": "y"}, "merge")


def test_pane_modes_map_to_named_writer_modes():
    assert merge_preview._PANE_MODE_TO_WRITE_MODE[MERGE_KEEP] is (
        MergeWriteMode.FILL_GAPS)
    assert merge_preview._PANE_MODE_TO_WRITE_MODE[OVERWRITE] is (
        MergeWriteMode.OVERWRITE)


def test_update_and_fill_gaps_are_different_decisions():
    src, tgt = {"Note": "source"}, {"Note": "target"}
    assert decide_merge_write(src, tgt, MergeWriteMode.UPDATE).writes == (
        ("Note", "source"),)
    # Fill-gaps: diverged non-empty target wins, nothing is written.
    assert decide_merge_write(src, tgt, MergeWriteMode.FILL_GAPS).writes == ()


# ---------------------------------------------------------------------------
# Empty definition: writer's, everywhere
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("empty", [None, "", "   ", "***", " *** ", {}, []])
def test_writer_empty_definition(empty):
    assert is_empty_value(empty)
    assert merge_preview._is_empty_ms_value(empty)


@pytest.mark.parametrize("empty", ["", "   ", "***"])
def test_merge_keep_fills_writer_empty_target(empty):
    result = diff_props(
        {"Gloss": {"en": "cat"}}, {"Gloss": {"en": empty}},
        MERGE_KEEP, _no_role)
    assert ("[en] cat", SegmentKind.ADDED) in _kinds(result, "Gloss")


@pytest.mark.parametrize("empty", ["", "   ", "***"])
def test_merge_keep_never_adds_writer_empty_source(empty):
    result = diff_props(
        {"Gloss": {"en": empty}}, {"Gloss": {"en": "cat"}},
        MERGE_KEEP, _no_role)
    kinds = _kinds(result, "Gloss")
    assert not any(kind is SegmentKind.ADDED for _text, kind in kinds)
    assert ("[en] cat", SegmentKind.UNCHANGED) in kinds


def test_merge_keep_plain_scalar_writer_empty():
    result = diff_props({"Note": "filled"}, {"Note": "***"},
                        MERGE_KEEP, _no_role)
    assert any(kind is SegmentKind.ADDED
               for _text, kind in _kinds(result, "Note"))
    result = diff_props({"Note": "  "}, {"Note": "kept"},
                        MERGE_KEEP, _no_role)
    kinds = _kinds(result, "Note")
    assert ("kept", SegmentKind.UNCHANGED) in kinds
    assert not any(kind is SegmentKind.ADDED for _text, kind in kinds)


# ---------------------------------------------------------------------------
# Pane renders the decision: writes added, deletions removed, rest noted
# ---------------------------------------------------------------------------

def test_overwrite_pane_matches_decision_writes_and_deletions():
    src = {"Gloss": {"en": "cat"}, "Note": ""}
    tgt = {"Gloss": {"en": "dog", "fr": "chat"}, "Note": "old"}
    decision = decide_merge_write(src, tgt, MergeWriteMode.OVERWRITE)
    assert decision.write_map() == {"Gloss": {"en": "cat"}}
    assert {(d.field, d.ws_id) for d in decision.deletions} == {
        ("Gloss", "fr"), ("Note", None)}

    result = diff_props(src, tgt, OVERWRITE, _no_role)
    gloss = _kinds(result, "Gloss")
    assert ("[en] dog", SegmentKind.REMOVED) in gloss
    assert ("[en] cat", SegmentKind.ADDED) in gloss
    assert ("[fr] chat", SegmentKind.REMOVED) in gloss
    assert _kinds(result, "Note") == [("old", SegmentKind.REMOVED)]


def test_overwrite_skipped_ws_is_neither_written_nor_blanked():
    src = {"Gloss": {"en": "cat", "fr": "chat"}}
    tgt = {"Gloss": {"en": "dog", "fr": "chien", "de": "Katze"}}
    result = diff_props(src, tgt, OVERWRITE, _no_role,
                        skipped_ws=("fr", "de"))
    gloss = _kinds(result, "Gloss")
    assert ("[en] cat", SegmentKind.ADDED) in gloss
    # SKIPped alternatives survive untouched, with the source noted.
    assert ("[fr] chien", SegmentKind.UNCHANGED) in gloss
    assert ("[de] Katze", SegmentKind.UNCHANGED) in gloss
    assert not any("chat" in text and kind is SegmentKind.ADDED
                   for text, kind in gloss)


def test_ws_map_reaches_the_decision():
    # Source en maps onto target tgt-vern, which already holds the same
    # text: the writer writes nothing, so the pane must add nothing.
    src = {"Gloss": {"en": "cat"}}
    tgt = {"Gloss": {"tgt-vern": "cat"}}
    result = diff_props(src, tgt, MERGE_KEEP, _no_role,
                        ws_map={"en": "tgt-vern"})
    kinds = _kinds(result, "Gloss")
    assert not any(kind is SegmentKind.ADDED for _text, kind in kinds)
    assert ("[tgt-vern] cat", SegmentKind.UNCHANGED) in kinds


def test_precomputed_decision_is_rendered_verbatim():
    src, tgt = {"Note": "source"}, {"Note": "target"}
    decision = decide_merge_write(src, tgt, MergeWriteMode.FILL_GAPS)
    result = diff_props(src, tgt, MERGE_KEEP, _no_role, decision=decision)
    kinds = _kinds(result, "Note")
    assert ("target", SegmentKind.UNCHANGED) in kinds
    assert not any(kind is SegmentKind.ADDED for _text, kind in kinds)


def test_fill_gaps_bool_never_written_and_pane_says_so():
    decision = decide_merge_write(
        {"Disabled": True}, {"Disabled": False}, MergeWriteMode.FILL_GAPS)
    assert decision.writes == ()
    result = diff_props({"Disabled": True}, {"Disabled": False},
                        MERGE_KEEP, _no_role)
    kinds = _kinds(result, "Disabled")
    assert ("False", SegmentKind.UNCHANGED) in kinds
    assert not any(kind is SegmentKind.ADDED for _text, kind in kinds)


# ---------------------------------------------------------------------------
# Shared lookups: one implementation, two contracts
# ---------------------------------------------------------------------------

class _Obj:
    def __init__(self, guid):
        self.guid = guid


class _LexEntryOps:
    def __init__(self, entries, senses):
        self._entries = entries
        self._senses = senses

    def GetAll(self):
        return list(self._entries)

    def GetSenses(self, entry):
        return list(self._senses.get(entry.guid, ()))


class _AlloOps:
    def __init__(self, allos):
        self._allos = allos

    def GetAll(self, entry):
        return list(self._allos.get(entry.guid, ()))


class _Target:
    def __init__(self):
        self.entry = _Obj("ENTRY-1")
        self.sense = _Obj("SENSE-1")
        self.allo = _Obj("ALLO-1")
        self.LexEntry = _LexEntryOps(
            [self.entry], {"ENTRY-1": [self.sense]})
        self.Allomorphs = _AlloOps({"ENTRY-1": [self.allo]})


def test_shared_lookups_find_entry_sense_allomorph():
    target = _Target()
    assert merge_preview._find_target_entry_by_guid(
        target, "entry-1") is target.entry
    assert merge_preview._find_target_sense_by_guid(
        target, "sense-1", "entry-1") is target.sense
    assert merge_preview._find_target_allo_by_guid(
        target, "allo-1", "entry-1") is target.allo
    # Pane contract: unscoped sense/allomorph scan still works.
    assert merge_preview._find_target_sense_by_guid(
        target, "sense-1") is target.sense
    assert merge_preview._find_target_allo_by_guid(
        target, "allo-1") is target.allo


def test_conflict_lookup_contract_stays_owner_required():
    target = _Target()
    assert conflict._find_target_entry_by_guid(target, "entry-1") is (
        target.entry)
    assert conflict._find_target_sense_by_guid(
        target, "sense-1", "entry-1") is target.sense
    # Writer side never widens to a whole-lexicon scan without an owner.
    assert conflict._find_target_sense_by_guid(target, "sense-1") is None
    assert conflict._find_target_allo_by_guid(target, "allo-1") is None
