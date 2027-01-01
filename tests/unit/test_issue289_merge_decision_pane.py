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


# --- #289 remainder: executors consume the decision; wizard context ------

def test_concat_decision_is_interactive_merge_semantics():
    d = decide_merge_write({"Note": "src"}, {"Note": "tgt"},
                           MergeWriteMode.CONCAT, run_id="GT-1")
    assert d.writes == (("Note", "tgt\n--- merged GT-1 ---\nsrc"),)
    # Scalar pair falls back to TAKE_SOURCE (R4), inside the decision.
    d2 = decide_merge_write({"Count": 3}, {"Count": 1},
                            MergeWriteMode.CONCAT, run_id="GT-1")
    assert d2.writes == (("Count", 3),)
    # Sequence union.
    d3 = decide_merge_write({"Tags": ["a", "b"]}, {"Tags": ["b", "c"]},
                            MergeWriteMode.CONCAT, run_id="GT-1")
    assert d3.writes == (("Tags", ["b", "c", "a"]),)


def test_apply_fill_gaps_semantic_writes_only_decided():
    calls = []

    class _Ops:
        def ApplySyncableProperties(self, obj, props, ws_map=None):
            calls.append(dict(props))

        def GetSyncableProperties(self, obj):
            return {"Name": {"en": "filled"}, "Note": "target"}

    written = conflict.apply_fill_gaps_semantic(
        {"Name": {"en": "filled", "fr": "rempli"}, "Note": "source"},
        {"Name": {"fr": "deja"}, "Note": "target"},
        _Ops(), object(), dropped=[])
    # fr target wins (fill-gaps), Note diverged target wins: only en fills.
    assert calls == [{"Name": {"en": "filled"}}]
    assert written == 1


def test_pane_mode_for_conflict_and_link_preview():
    from gramtrans.Lib.models import ConflictMode
    assert merge_preview.pane_mode_for_conflict(
        ConflictMode.UPDATE) == merge_preview.UPDATE
    assert merge_preview.pane_mode_for_conflict(
        ConflictMode.LINK) == merge_preview.LINK_ONLY
    assert merge_preview.pane_mode_for_conflict(
        ConflictMode.OVERWRITE) == OVERWRITE
    assert merge_preview.pane_mode_for_conflict(
        ConflictMode.ADD_NEW) == merge_preview.NEW
    assert merge_preview.pane_mode_for_conflict(
        ConflictMode.UPDATE, in_target=False) == merge_preview.NEW
    # LINK preview: target unchanged, source-only noted, nothing added.
    result = diff_props({"Name": {"en": "src"}, "Extra": "x"},
                        {"Name": {"en": "tgt"}},
                        merge_preview.LINK_ONLY, _no_role)
    kinds = [k for _t, k in _kinds(result, "Name")]
    assert SegmentKind.ADDED not in kinds
    assert any(k is SegmentKind.NOTE for _t, k in _kinds(result, "Extra"))


def test_update_pane_mode_renders_update_decision():
    result = diff_props({"Name": {"en": "src", "fr": "nouveau"}},
                        {"Name": {"en": "tgt", "de": "ziel"}},
                        merge_preview.UPDATE, _no_role)
    kinds = _kinds(result, "Name")
    assert any(k is SegmentKind.ADDED and "src" in t for t, k in kinds)
    assert any(k is SegmentKind.REMOVED and "tgt" in t for t, k in kinds)
    # Target-only de alternative survives Merge: unchanged, never removed.
    assert any(k is SegmentKind.UNCHANGED and "ziel" in t for t, k in kinds)
    assert not any(k is SegmentKind.REMOVED and "ziel" in t
                   for t, k in kinds)


def test_sequence_member_display_follows_decision():
    src, tgt = {"Tags": ["a", "b"]}, {"Tags": ["b", "c"]}
    # FILL_GAPS writes no sequence: source-only member is a note.
    kinds = _kinds(diff_props(src, tgt, MERGE_KEEP, _no_role), "Tags")
    assert not any(k is SegmentKind.ADDED for _t, k in kinds)
    assert any(k is SegmentKind.NOTE and "not applied: a" in t for t, k in kinds)
    # OVERWRITE replaces: a added, c removed.
    kinds = _kinds(diff_props(src, tgt, OVERWRITE, _no_role), "Tags")
    assert ("a", SegmentKind.ADDED) in kinds
    assert ("c", SegmentKind.REMOVED) in kinds
    # UPDATE writes source sequence, never removes target-only member.
    kinds = _kinds(diff_props(src, tgt, merge_preview.UPDATE, _no_role),
                   "Tags")
    assert ("a", SegmentKind.ADDED) in kinds
    assert ("c", SegmentKind.UNCHANGED) in kinds


def test_unwritable_key_projection_shared_with_writer():
    assert conflict.unwritable_props_keys("natural_classes") == (
        "PhonemeGuids",)
    result = diff_props({"PhonemeGuids": ["g1", "g2"]},
                        {"PhonemeGuids": ["g2"]},
                        merge_preview.UPDATE, _no_role,
                        category="natural_classes")
    kinds = _kinds(result, "PhonemeGuids")
    assert not any(k is SegmentKind.ADDED for _t, k in kinds)
    assert any(k is SegmentKind.NOTE for _t, k in kinds)


def test_service_translates_generic_overwrite_via_conflict_mode():
    from gramtrans.Lib.models import ConflictMode
    svc = merge_preview.MergePreviewService(
        None, None, conflict_modes={"pos": ConflictMode.UPDATE})
    # No props fetch possible offline; translation is observable via the
    # cache key the preview is stored under.
    svc.preview_for("pos", "s" * 8, "t" * 8, "in_target", OVERWRITE)
    assert ("pos", "s" * 8, "t" * 8, merge_preview.UPDATE) in (
        svc._preview_cache)
    # Explicit SIMILAR resolution stays OVERWRITE.
    svc.preview_for("pos", "s" * 8, "t" * 8, "similar", OVERWRITE,
                    explicit_mode=True)
    assert ("pos", "s" * 8, "t" * 8, OVERWRITE) in svc._preview_cache
