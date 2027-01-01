"""Issue #15 remainder: collection refs, sense/example-owner fields,
wizard checkbox, saved-selection persistence (spec 041 decision records).

Offline fakes only; live behaviour remains the live-LCM gate named in
specs/041-link-stale-reference-repoint/tasks.md -- not claimed here.
"""
from __future__ import annotations

import json
import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from gramtrans.Lib import categories as c
from gramtrans.Lib import preview
from gramtrans.Lib.models import (
    CategoryScope,
    ConflictMode,
    GrammarCategory,
    Selection,
)


class _Ref:
    def __init__(self, guid, cls):
        self.guid = guid
        self.ClassName = cls
        self.SubPossibilitiesOS = []


def _poss_list(items):
    return SimpleNamespace(PossibilitiesOS=list(items))


def _proj(entries, poses=(), **lexdb_lists):
    lexdb = SimpleNamespace(
        Entries=entries,
        MorphTypesOA=_poss_list([]),
        SenseTypesOA=_poss_list(lexdb_lists.get("sense_types", ())),
        VariantEntryTypesOA=_poss_list(lexdb_lists.get("variant_types", ())),
        ComplexEntryTypesOA=_poss_list(lexdb_lists.get("complex_types", ())),
        ExtendedNoteTypesOA=_poss_list(
            lexdb_lists.get("extended_note_types", ())),
    )
    lp = SimpleNamespace(
        LexDbOA=lexdb,
        PartsOfSpeechOA=_poss_list(poses),
        StatusOA=_poss_list(lexdb_lists.get("statuses", ())),
        TranslationTagsOA=_poss_list(lexdb_lists.get("translation_types", ())),
    )
    return SimpleNamespace(Cache=SimpleNamespace(LangProject=lp))


def _sel(cats=(GrammarCategory.AFFIXES,), mode=ConflictMode.LINK, flag=True):
    return Selection(
        categories={cat: True for cat in cats},
        category_conflict_modes={cat: mode for cat in cats},
        repoint_stale_refs=flag)


def _entry(guid, form, senses=(), msas=(), refs=()):
    return SimpleNamespace(
        guid=guid, ClassName="LexEntry", AlternateFormsOS=[],
        LexemeFormOA=form, SensesOS=list(senses),
        MorphoSyntaxAnalysesOC=list(msas), EntryRefsOS=list(refs))


def _allo(guid, infl=()):
    return SimpleNamespace(
        guid=guid, ClassName="MoAffixAllomorph",
        MsEnvPartOfSpeechRA=None, MorphTypeRA=None,
        InflectionClassesRC=list(infl))


def _pos(guid, slots=(), infl_classes=()):
    p = _Ref(guid, "PartOfSpeech")
    p.AffixSlotsOC = list(slots)
    p.InflectionClassesOC = list(infl_classes)
    return p


def _move(src, tgt, sel):
    ctx = SimpleNamespace(source_handle=src,
                          _run_plan=SimpleNamespace(selection=sel))
    skips = c._run_ref_repoint_pass(ctx, tgt)
    return ctx, skips


# --- pure collection predicate ---------------------------------------------

def test_collection_classify_add_unresolved_extra_and_stale_remove():
    a, b = _Ref("a", "MoInflAffixSlot"), _Ref("b", "MoInflAffixSlot")
    extra = _Ref("x", "MoInflAffixSlot")          # valid local addition
    wrong = _Ref("w", "PartOfSpeech")             # provably stale member
    rows = c.classify_collection_repoint(
        [a, b], [extra, wrong], {"a": a})         # b unresolvable
    assert rows == [
        (c.REPOINT, a, c.REPOINT_ACTION_ADD),
        (c.REPOINT_SKIP_UNRESOLVED, None, c.REPOINT_ACTION_ADD),
        (c.REPOINT_SKIP_NOT_STALE, None, c.REPOINT_ACTION_REMOVE),
        (c.REPOINT, wrong, c.REPOINT_ACTION_REMOVE),
    ]
    # Empty source: nothing to repair toward, local members untouched.
    assert c.classify_collection_repoint([], [extra], {}) == []
    # Already in sync: no rows.
    assert c.classify_collection_repoint([a], [a], {"a": a}) == []


# --- collections on an affix entry: SlotsRC, InflectionClassesRC, entry-ref -

def _affix_world():
    slot = _Ref("slot1", "MoInflAffixSlot")
    icls = _Ref("ic1", "MoInflClass")
    icls.SubclassesOC = []
    vtype = _Ref("vt1", "LexEntryType")
    comp = _entry("comp1", SimpleNamespace(
        guid="cf1", ClassName="MoStemAllomorph"))
    msa = SimpleNamespace(guid="msa1", ClassName="MoInflAffMsa",
                          SlotsRC=[slot])
    ref = SimpleNamespace(
        guid="ref1", ClassName="LexEntryRef",
        VariantEntryTypesRS=[vtype], ComplexEntryTypesRS=[],
        ComponentLexemesRS=[comp], PrimaryLexemesRS=[])
    src_entry = _entry("e1", _allo("a1", infl=[icls]), msas=[msa], refs=[ref])
    src = _proj([src_entry, comp], poses=[_pos("p1", [slot], [icls])],
                variant_types=[vtype])

    t_slot = _Ref("slot1", "MoInflAffixSlot")
    t_icls = _Ref("ic1", "MoInflClass")
    t_icls.SubclassesOC = []
    t_vtype = _Ref("vt1", "LexEntryType")
    t_comp = _entry("comp1", SimpleNamespace(
        guid="cf1", ClassName="MoStemAllomorph"))
    t_allo = _allo("a1")
    t_msa = SimpleNamespace(guid="msa1", ClassName="MoInflAffMsa",
                            SlotsRC=[])
    t_ref = SimpleNamespace(
        guid="ref1", ClassName="LexEntryRef",
        VariantEntryTypesRS=[], ComplexEntryTypesRS=[],
        ComponentLexemesRS=[], PrimaryLexemesRS=[])
    t_entry = _entry("e1", t_allo, msas=[t_msa], refs=[t_ref])
    tgt = _proj([t_entry, t_comp], poses=[_pos("p1", [t_slot], [t_icls])],
                variant_types=[t_vtype])
    return src, tgt, t_allo, t_msa, t_ref, (t_icls, t_slot, t_vtype, t_comp)


def test_collection_refs_repointed_preview_equals_move_idempotent():
    src, tgt, t_allo, t_msa, t_ref, (t_icls, t_slot, t_vtype, t_comp) = \
        _affix_world()
    sel = _sel()
    rows = c.compute_ref_repoints(src, tgt, sel)
    assert [(r[5], r[6]) for r in rows] == [
        ("InflectionClassesRC", "add"),
        ("SlotsRC", "add"),
        ("VariantEntryTypesRS", "add"),
        ("ComponentLexemesRS", "add"),
    ]
    plan = SimpleNamespace(
        selection=sel,
        context=SimpleNamespace(source_handle=src, target_handle=tgt))
    assert preview.count_ref_repoints(plan) == len(rows) == 4
    ctx, skips = _move(src, tgt, sel)
    assert skips == [] and ctx._ref_repoint_writes == 4
    assert t_allo.InflectionClassesRC == [t_icls]
    assert t_msa.SlotsRC == [t_slot]
    assert t_ref.VariantEntryTypesRS == [t_vtype]
    assert t_ref.ComponentLexemesRS == [t_comp]
    # Idempotent: repaired collections classify NOOP, zero further writes.
    assert c.compute_ref_repoints(src, tgt, sel) == []
    ctx2, _ = _move(src, tgt, sel)
    assert ctx2._ref_repoint_writes == 0


def test_collection_valid_extra_member_never_removed():
    src, tgt, _a, t_msa, _r, _t = _affix_world()
    local = _Ref("slot-local", "MoInflAffixSlot")
    t_msa.SlotsRC = [local]
    ctx, skips = _move(src, tgt, _sel())
    assert local in t_msa.SlotsRC  # reported, not removed
    assert any("SlotsRC" in s.detail and "not provably stale" in s.detail
               for s in skips)


def test_collection_unresolvable_member_skips_without_write():
    src, tgt, _a, t_msa, _r, _t = _affix_world()
    # Slot referent absent from target POS pool.
    tgt.Cache.LangProject.PartsOfSpeechOA.PossibilitiesOS[0].AffixSlotsOC = []
    rows = [r for r in c.compute_ref_repoints(src, tgt, _sel())
            if r[5] == "SlotsRC"]
    assert [(r[2], r[6]) for r in rows] == [
        (c.REPOINT_SKIP_UNRESOLVED, "add")]
    _ctx, skips = _move(src, tgt, _sel())
    assert t_msa.SlotsRC == []
    assert any("SlotsRC" in s.detail for s in skips)


# --- sense / example-owner fields, governed by the owning entry ------------

def _stem_world(tgt_sense_type=None):
    stype = _Ref("st1", "CmPossibility")
    status = _Ref("sta1", "CmPossibility")
    ttype = _Ref("tt1", "CmPossibility")
    ntype = _Ref("nt1", "CmPossibility")
    trans = SimpleNamespace(guid="tr1", ClassName="CmTranslation",
                            TypeRA=ttype)
    note = SimpleNamespace(guid="n1", ClassName="LexExtendedNote",
                           ExtendedNoteTypeRA=ntype, ExamplesOS=[])
    sense = SimpleNamespace(
        guid="s1", ClassName="LexSense", SenseTypeRA=stype,
        StatusRA=status, SensesOS=[], ExtendedNoteOS=[note],
        ExamplesOS=[SimpleNamespace(
            guid="ex1", ClassName="LexExampleSentence",
            TranslationsOC=[trans])])
    form = SimpleNamespace(guid="f1", ClassName="MoStemAllomorph")
    src = _proj([_entry("e1", form, senses=[sense])],
                sense_types=[stype], statuses=[status],
                translation_types=[ttype], extended_note_types=[ntype])

    t_stype, t_status = _Ref("st1", "CmPossibility"), _Ref("sta1", "CmPossibility")
    t_ttype, t_ntype = _Ref("tt1", "CmPossibility"), _Ref("nt1", "CmPossibility")
    t_trans = SimpleNamespace(guid="tr1", ClassName="CmTranslation",
                              TypeRA=None)
    t_note = SimpleNamespace(guid="n1", ClassName="LexExtendedNote",
                             ExtendedNoteTypeRA=None, ExamplesOS=[])
    t_sense = SimpleNamespace(
        guid="s1", ClassName="LexSense", SenseTypeRA=tgt_sense_type,
        StatusRA=None, SensesOS=[], ExtendedNoteOS=[t_note],
        ExamplesOS=[SimpleNamespace(
            guid="ex1", ClassName="LexExampleSentence",
            TranslationsOC=[t_trans])])
    t_form = SimpleNamespace(guid="f1", ClassName="MoStemAllomorph")
    tgt = _proj([_entry("e1", t_form, senses=[t_sense])],
                sense_types=[t_stype], statuses=[t_status],
                translation_types=[t_ttype], extended_note_types=[t_ntype])
    return src, tgt, t_sense, t_trans, t_note, (t_stype, t_status, t_ttype, t_ntype)


def test_sense_owner_fields_governed_by_stems_link():
    src, tgt, t_sense, t_trans, t_note, refs = _stem_world()
    sel = _sel(cats=(GrammarCategory.STEMS,))
    rows = c.compute_ref_repoints(src, tgt, sel)
    assert [(r[5], r[7], r[8]) for r in rows] == [
        ("SenseTypeRA", "sense", GrammarCategory.STEMS),
        ("StatusRA", "sense", GrammarCategory.STEMS),
        ("ExtendedNoteTypeRA", "extended note", GrammarCategory.STEMS),
        ("TypeRA", "translation", GrammarCategory.STEMS),
    ]
    ctx, skips = _move(src, tgt, sel)
    assert skips == [] and ctx._ref_repoint_writes == 4
    assert (t_sense.SenseTypeRA, t_sense.StatusRA) == refs[:2]
    assert t_note.ExtendedNoteTypeRA is refs[3]
    assert t_trans.TypeRA is refs[2]
    assert c.compute_ref_repoints(src, tgt, sel) == []


def test_sense_fields_not_governed_by_affixes_or_update_or_flag_off():
    src, tgt, *_ = _stem_world()
    # Stem entry, AFFIXES-only selection: governing category is STEMS.
    assert c.compute_ref_repoints(src, tgt, _sel()) == []
    # STEMS in UPDATE mode has its own write path: no re-point rows.
    assert c.compute_ref_repoints(
        src, tgt, _sel(cats=(GrammarCategory.STEMS,),
                       mode=ConflictMode.UPDATE)) == []
    # Opt-in flag off: nothing, whatever the categories/modes.
    assert c.compute_ref_repoints(
        src, tgt, _sel(cats=(GrammarCategory.STEMS,), flag=False)) == []


def test_sense_valid_different_ref_untouched():
    other = _Ref("st9", "CmPossibility")
    src, tgt, t_sense, *_ = _stem_world(tgt_sense_type=other)
    ctx, skips = _move(src, tgt, _sel(cats=(GrammarCategory.STEMS,)))
    assert t_sense.SenseTypeRA is other
    assert any(s.detail.startswith("SenseTypeRA on sense")
               and "not provably stale" in s.detail
               and s.category is GrammarCategory.STEMS for s in skips)


# --- saved-selection persistence --------------------------------------------

def test_saved_selection_round_trip_preserves_repoint_flag():
    sel = Selection(
        categories={GrammarCategory.AFFIXES: True,
                    GrammarCategory.STEMS: True},
        category_conflict_modes={GrammarCategory.AFFIXES: ConflictMode.LINK,
                                 GrammarCategory.STEMS: ConflictMode.UPDATE},
        category_scopes={GrammarCategory.AFFIXES: CategoryScope.ALL},
        leaf_item_picks={GrammarCategory.AFFIXES: frozenset({"e1"})},
        excluded_deps=frozenset({"d1"}),
        repoint_stale_refs=True)
    back = Selection.from_saved_dict(
        json.loads(json.dumps(sel.to_saved_dict())))
    assert back == sel
    assert back.repoint_stale_refs is True


def test_legacy_saved_selection_without_flag_loads_off():
    legacy = {"categories": {"affixes": True},
              "category_conflict_modes": {"affixes": "link"}}
    sel = Selection.from_saved_dict(legacy)
    assert sel.repoint_stale_refs is False
    assert sel.conflict_mode_for(GrammarCategory.AFFIXES) is ConflictMode.LINK
    with pytest.raises(ValueError):
        Selection.from_saved_dict({"categories": {"nope": True}})


# --- wizard checkbox ----------------------------------------------------------

def test_finish_page_repoint_checkbox_default_off_and_invalidates_plan():
    try:
        from PyQt6 import QtWidgets
    except ImportError as exc:  # no Qt / no libEGL in this VM; CI runs it
        pytest.skip(f"PyQt6.QtWidgets unavailable: {exc}")
    if not isinstance(getattr(QtWidgets, "QCheckBox", None), type):
        pytest.skip("PyQt6.QtWidgets is a test stub in this run")
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from gramtrans.Lib.ui.selection_wizard import _PageFinish
    page = _PageFinish(report_sink=None, modify_allowed=True)
    assert page.repoint_stale_refs() is False
    page._cached_plan = object()
    page._repoint_cb.setChecked(True)
    assert page.repoint_stale_refs() is True
    assert page._cached_plan is None  # previewed plan no longer authorises
    page._repoint_cb.setChecked(False)
    assert page.repoint_stale_refs() is False
    del app
