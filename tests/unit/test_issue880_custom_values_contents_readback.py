"""Issue #880: Contents must read back in custom_values._copy_st_text_paragraphs."""

from __future__ import annotations

import sys
import types
from types import SimpleNamespace

from gramtrans.Lib.custom_values import ValueFiller


def _install_fake_lcm(monkeypatch):
    class _IdentityCast:
        def __new__(cls, obj):
            return obj

    class IStText(_IdentityCast):
        pass

    fake_lcm = types.ModuleType("SIL.LCModel")
    fake_lcm.IStText = IStText

    class _FakeTsString:
        def __init__(self, text, ws_handle=None):
            self.Text = text
            self.text = text

    fake_text_ns = types.ModuleType("SIL.LCModel.Core.Text")
    fake_text_ns.TsStringUtils = types.SimpleNamespace(
        MakeString=lambda s, ws: _FakeTsString(s, ws))

    monkeypatch.setitem(
        sys.modules, "SIL", sys.modules.get("SIL") or types.ModuleType("SIL"))
    monkeypatch.setitem(sys.modules, "SIL.LCModel", fake_lcm)
    monkeypatch.setitem(sys.modules, "SIL.LCModel.Core.Text", fake_text_ns)


class _FakeParagraphsOS(list):
    def Add(self, obj):
        self.append(obj)

    def RemoveAt(self, index):
        del self[index]


class _SilentContentsPara:
    def __init__(self):
        self._contents = None

    @property
    def Contents(self):
        return self._contents

    @Contents.setter
    def Contents(self, value):
        del value


class _OkPara:
    def __init__(self):
        self.Contents = None


class _FakeParaFactory:
    def __init__(self, para_cls):
        self._para_cls = para_cls

    def Create(self, *args, **kwargs):
        return self._para_cls()


class _FakeTarget:
    def __init__(self, para_cls=_OkPara):
        self.Cache = SimpleNamespace(DefaultAnalWs=1)
        self._para_cls = para_cls

    def GetFactory(self, name):
        return _FakeParaFactory(self._para_cls)


def _source_para(text: str):
    return SimpleNamespace(Contents=SimpleNamespace(Text=text))


def _run_copy(monkeypatch, para_cls, text="Hello."):
    import gramtrans.Lib.categories as cats
    import gramtrans.Lib.owned as owned_mod

    _install_fake_lcm(monkeypatch)
    monkeypatch.setattr(cats, "_is_dotnet", lambda _x: False)
    monkeypatch.setattr(cats, "_as_st_txt_para", lambda p: p)
    monkeypatch.setattr(cats, "_tss_read_text", lambda tss: getattr(tss, "Text", ""))
    monkeypatch.setattr(
        owned_mod, "_get_owned_factory",
        lambda _target, _name: _FakeParaFactory(para_cls))

    target = _FakeTarget(para_cls)
    tgt_st = SimpleNamespace(ParagraphsOS=_FakeParagraphsOS())
    src_st = SimpleNamespace(ParagraphsOS=[_source_para(text)])

    filler = ValueFiller(
        source=SimpleNamespace(Cache=SimpleNamespace()),
        target=target,
        records=(),
        ws_map={},
        write=True,
    )
    drops = []
    filler._copy_st_text_paragraphs(
        src_st, tgt_st, lambda _item, reason: drops.append(reason))
    return drops, tgt_st


def test_copy_st_text_silent_contents_emits_write_failed(monkeypatch):
    drops, tgt_st = _run_copy(monkeypatch, _SilentContentsPara)
    assert any("WRITE_FAILED" in d for d in drops)
    assert len(tgt_st.ParagraphsOS) == 1


def test_copy_st_text_contents_success(monkeypatch):
    import gramtrans.Lib.categories as cats

    drops, tgt_st = _run_copy(monkeypatch, _OkPara, text="Copy me.")
    assert drops == []
    assert len(tgt_st.ParagraphsOS) == 1
    assert cats._tss_read_text(tgt_st.ParagraphsOS[0].Contents) == "Copy me."



def _filler():
    return ValueFiller(
        source=SimpleNamespace(Cache=SimpleNamespace()),
        target=_FakeTarget(),
        records=(),
        ws_map={},
        write=True,
    )


def test_copy_st_text_duck_paragraphs_silent_noop_drops():
    # Same-conversion sibling site: duck-seam paragraphs assignment.
    class _SilentParagraphsSt:
        def __init__(self):
            self._paragraphs = []

        @property
        def paragraphs(self):
            return self._paragraphs

        @paragraphs.setter
        def paragraphs(self, value):
            del value  # stores nothing

    drops = []
    landed = _filler()._copy_st_text_paragraphs(
        SimpleNamespace(paragraphs=["Hello."]), _SilentParagraphsSt(),
        lambda _item, reason: drops.append(reason))

    assert landed is False
    assert any("WRITE_FAILED" in d for d in drops)


def test_ensure_target_st_text_silent_setobjprop_raises(monkeypatch):
    # Same-conversion sibling site: SetObjProp read-back raises
    # WRITE_FAILED into _owning_st_text's existing drop path.
    import pytest

    import gramtrans.Lib.owned as owned_mod

    monkeypatch.setattr(
        owned_mod, "_get_owned_factory",
        lambda _target, _name: SimpleNamespace(
            Create=lambda: SimpleNamespace(Hvo=99)))
    filler = _filler()
    filler.__dict__["_tgt"] = SimpleNamespace(
        get_ObjectProp=lambda _hvo, _flid: 0,
        SetObjProp=lambda _hvo, _flid, _value: None)  # silent no-op

    with pytest.raises(RuntimeError, match="WRITE_FAILED"):
        filler._ensure_target_st_text(7, 42)
