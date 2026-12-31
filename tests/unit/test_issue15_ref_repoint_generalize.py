"""Issue #15 generalization: MorphTypeRA joins MsEnvPartOfSpeechRA on the
opt-in stale-reference re-point allow-list (same owner/cast/gating seam).
Offline fakes only; live gate remains
tests/integration/test_issue15_link_repoint_live.py (extended scope needs
a live run -- named remainder, not claimed here)."""
from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import categories as c
from gramtrans.Lib import deferred_links as dl
from gramtrans.Lib import preview
from gramtrans.Lib.models import ConflictMode, GrammarCategory, Selection


class _Ref:
    def __init__(self, guid, cls):
        self.guid = guid
        self.ClassName = cls
        self.SubPossibilitiesOS = []


def _allo(guid, msenv=None, morph=None):
    return SimpleNamespace(guid=guid, ClassName="MoAffixAllomorph",
                           MsEnvPartOfSpeechRA=msenv, MorphTypeRA=morph)


def _proj(allos, poses=(), morph_types=()):
    entries = [SimpleNamespace(guid="e" + a.guid, AlternateFormsOS=[],
                               LexemeFormOA=a) for a in allos]
    lp = SimpleNamespace(
        LexDbOA=SimpleNamespace(
            Entries=entries,
            MorphTypesOA=SimpleNamespace(PossibilitiesOS=list(morph_types))),
        PartsOfSpeechOA=SimpleNamespace(PossibilitiesOS=list(poses)))
    return SimpleNamespace(Cache=SimpleNamespace(LangProject=lp))


def _sel(flag=True, mode=ConflictMode.LINK):
    return Selection(categories={GrammarCategory.AFFIXES: True},
                     category_conflict_modes={GrammarCategory.AFFIXES: mode},
                     repoint_stale_refs=flag)


def _world(tgt_morph=None):
    mt = _Ref("mt1", "MoMorphType")
    src = _proj([_allo("a1", morph=mt)], morph_types=[mt])
    t_mt = _Ref("mt1", "MoMorphType")
    tgt_allo = _allo("a1", morph=tgt_morph)
    tgt = _proj([tgt_allo], morph_types=[t_mt])
    return src, tgt, tgt_allo, t_mt


def test_morph_type_stale_null_repointed_and_idempotent():
    src, tgt, tgt_allo, t_mt = _world()
    rows = c.compute_ref_repoints(src, tgt, _sel())
    assert [(r[2], r[5]) for r in rows] == [(c.REPOINT, "MorphTypeRA")]
    ctx = SimpleNamespace(source_handle=src,
                          _run_plan=SimpleNamespace(selection=_sel()))
    assert c._run_ref_repoint_pass(ctx, tgt) == []
    assert ctx._ref_repoint_writes == 1
    assert tgt_allo.MorphTypeRA is t_mt
    assert c.compute_ref_repoints(src, tgt, _sel()) == []


def test_morph_type_valid_different_untouched():
    other = _Ref("mt9", "MoMorphType")
    src, tgt, tgt_allo, _t = _world(tgt_morph=other)
    ctx = SimpleNamespace(source_handle=src,
                          _run_plan=SimpleNamespace(selection=_sel()))
    skips = c._run_ref_repoint_pass(ctx, tgt)
    assert ctx._ref_repoint_writes == 0 and tgt_allo.MorphTypeRA is other
    assert len(skips) == 1
    assert skips[0].detail.startswith("MorphTypeRA on allomorph")
    assert "not provably stale" in skips[0].detail


def test_morph_type_unresolvable_skips():
    mt = _Ref("mt1", "MoMorphType")
    src = _proj([_allo("a1", morph=mt)], morph_types=[mt])
    tgt = _proj([_allo("a1")], morph_types=[])  # referent absent in target
    rows = c.compute_ref_repoints(src, tgt, _sel())
    assert [(r[2], r[5]) for r in rows] == [
        (c.REPOINT_SKIP_UNRESOLVED, "MorphTypeRA")]


def test_flag_off_and_wrong_mode_yield_nothing():
    src, tgt, _a, _t = _world()
    assert c.compute_ref_repoints(src, tgt, _sel(flag=False)) == []
    assert c.compute_ref_repoints(
        src, tgt, _sel(mode=ConflictMode.ADD_NEW)) == []


def test_both_fields_one_allomorph_two_rows_two_writes():
    pos = _Ref("p1", "PartOfSpeech")
    mt = _Ref("mt1", "MoMorphType")
    src = _proj([_allo("a1", msenv=pos, morph=mt)],
                poses=[pos], morph_types=[mt])
    t_pos, t_mt = _Ref("p1", "PartOfSpeech"), _Ref("mt1", "MoMorphType")
    tgt_allo = _allo("a1")
    tgt = _proj([tgt_allo], poses=[t_pos], morph_types=[t_mt])
    rows = c.compute_ref_repoints(src, tgt, _sel())
    assert [r[5] for r in rows] == ["MsEnvPartOfSpeechRA", "MorphTypeRA"]
    ctx = SimpleNamespace(source_handle=src,
                          _run_plan=SimpleNamespace(selection=_sel()))
    assert c._run_ref_repoint_pass(ctx, tgt) == []
    assert ctx._ref_repoint_writes == 2
    assert tgt_allo.MsEnvPartOfSpeechRA is t_pos
    assert tgt_allo.MorphTypeRA is t_mt
    assert c.compute_ref_repoints(src, tgt, _sel()) == []


def test_preview_and_deferred_link_label_actual_field():
    src, tgt, _a, _t = _world()
    sel = _sel()
    plan = SimpleNamespace(
        selection=sel,
        context=SimpleNamespace(source_handle=src, target_handle=tgt))
    lines = preview.render_ref_repoints(plan)
    assert any("Re-point  MorphTypeRA on allomorph" in ln for ln in lines)
    assert preview.count_ref_repoints(plan) == 1
    links = dl.links_from_bindings(
        include_ref_repoint=True,
        ref_repoint_rows=tuple(c.compute_ref_repoints(src, tgt, sel)))
    repoint = [l for l in links if l.kind is dl.DeferredLinkKind.REF_REPOINT]
    assert [l.attr for l in repoint] == ["MorphTypeRA"]
