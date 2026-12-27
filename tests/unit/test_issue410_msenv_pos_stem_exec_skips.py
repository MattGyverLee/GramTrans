"""Issue #410 — MsEnvPartOfSpeechRA and StemNameRA drops reach extra_skips."""
from types import SimpleNamespace

from gramtrans.Lib import owned
from gramtrans.Lib.models import GrammarCategory, SkipReason


def _allo(guid="aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee", **attrs):
    base = dict(guid=guid, Guid=guid, ClassName="MoAffixAllomorph")
    base.update(attrs)
    return SimpleNamespace(**base)


def _pos(guid="11111111-2222-3333-4444-555555555555"):
    return SimpleNamespace(guid=guid, Guid=guid, ClassName="PartOfSpeech")


def test_msenv_pos_uncreatable_sinks_to_exec_skips(monkeypatch):
    monkeypatch.setattr(owned, "_resolve_or_create_msenv_pos", lambda *_a: None)
    exec_skips = []
    ctx = SimpleNamespace(
        _exec_skips=exec_skips,
        _closure_category=GrammarCategory.AFFIXES,
        target_handle=SimpleNamespace(),
    )
    owned._reproduce_msenv_pos_ra(
        _allo(MsEnvPartOfSpeechRA=_pos()),
        _allo(),
        ctx, "tag", {}, None)
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.AFFIXES
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "MsEnvPartOfSpeechRA" in sk.detail
    assert "could not be created" in sk.detail


def test_msenv_pos_write_failure_sinks_to_exec_skips(monkeypatch):
    def _boom(*_a, **_k):
        raise RuntimeError("LCM refused the write")

    class _Unassignable:
        guid = Guid = "new-allo"
        MsEnvPartOfSpeechRA = property(lambda self: None, _boom)

    monkeypatch.setattr(owned, "_resolve_or_create_msenv_pos", lambda *_a: _pos())
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    owned._reproduce_msenv_pos_ra(
        _allo(MsEnvPartOfSpeechRA=_pos()),
        _Unassignable(),
        ctx, "tag", {}, None)
    assert len(exec_skips) == 1
    assert "write failed" in exec_skips[0].detail


def test_stem_name_unresolved_sinks_to_exec_skips(monkeypatch):
    monkeypatch.setattr(owned, "_resolve_target_pos_by_guid", lambda *_a, **_k: None)
    stem = SimpleNamespace(guid="stem-guid", Guid="stem-guid", ClassName="CmStemName")
    monkeypatch.setattr(owned, "_owner_of", lambda _sn: _pos())
    exec_skips = []
    ctx = SimpleNamespace(
        _exec_skips=exec_skips,
        target_handle=SimpleNamespace(),
        source_handle=None,
    )
    src = _allo(ClassName="MoStemAllomorph", StemNameRA=stem)
    new = _allo(ClassName="MoStemAllomorph")
    owned._reproduce_stem_name_ra(src, new, ctx, None)
    assert len(exec_skips) == 1
    assert exec_skips[0].reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "StemNameRA" in exec_skips[0].detail


def test_stem_name_still_uses_dropped_list_when_wired(monkeypatch):
    monkeypatch.setattr(owned, "_resolve_target_pos_by_guid", lambda *_a, **_k: None)
    stem = SimpleNamespace(guid="stem-guid", Guid="stem-guid", ClassName="CmStemName")
    monkeypatch.setattr(owned, "_owner_of", lambda _sn: _pos())
    dropped = []
    exec_skips = []
    # Collector path: exec_skips unwired (wired exec_skips now takes
    # precedence over the local list, #727 throwaway-dropped fix).
    ctx = SimpleNamespace(_exec_skips=None, target_handle=SimpleNamespace(),
                          source_handle=None)
    src = _allo(ClassName="MoStemAllomorph", StemNameRA=stem)
    owned._reproduce_stem_name_ra(src, _allo(ClassName="MoStemAllomorph"), ctx, dropped)
    assert len(dropped) == 1
    assert dropped[0].field_name == "StemNameRA"
    assert len(exec_skips) == 0