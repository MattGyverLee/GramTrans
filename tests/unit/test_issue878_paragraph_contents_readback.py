"""Issue #878: IStTxtPara.Contents must read back after _raw_create_paragraph."""

import sys
import types

import pytest

from gramtrans.Lib import texts


def _install_fake_lcm_paragraph_factory(monkeypatch):
    class _IdentityCast:
        def __new__(cls, obj):
            return obj

    class IText(_IdentityCast):
        pass

    class IStTxtParaFactory(_IdentityCast):
        pass

    fake_lcm = types.ModuleType("SIL.LCModel")
    fake_lcm.IText = IText
    fake_lcm.IStTxtParaFactory = IStTxtParaFactory

    class _FakeTsString:
        def __init__(self, text, ws_handle):
            self.text = text
            self.ws_handle = ws_handle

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


class _FakeContentsOA:
    def __init__(self):
        self.ParagraphsOS = _FakeParagraphsOS()


class _FakeRawTargetText:
    def __init__(self):
        self.ContentsOA = _FakeContentsOA()


class _SilentContentsPara:
    """Add lands; Contents assignment is a silent no-op."""

    def __init__(self):
        self._contents = None

    @property
    def Contents(self):
        return self._contents

    @Contents.setter
    def Contents(self, value):
        del value  # setter runs but stores nothing (LCM silent no-op shape)


class _OkPara:
    def __init__(self):
        self.Contents = None


class _FakeRawFactory:
    def __init__(self, para_cls):
        self._para_cls = para_cls

    def Create(self, *args, **kwargs):
        return self._para_cls()


class _FakeRawTarget:
    def __init__(self, para_cls=_OkPara):
        self._para_cls = para_cls

    def GetFactory(self, interface_type):
        return _FakeRawFactory(self._para_cls)


def test_raw_create_silent_contents_noop_returns_none(monkeypatch):
    _install_fake_lcm_paragraph_factory(monkeypatch)
    target_text = _FakeRawTargetText()
    target = _FakeRawTarget(_SilentContentsPara)

    out = texts._raw_create_paragraph(
        target, target_text, "ká ", ws_handle=1)

    assert out is None
    assert len(target_text.ContentsOA.ParagraphsOS) == 1


def test_raw_create_contents_success_unchanged(monkeypatch):
    _install_fake_lcm_paragraph_factory(monkeypatch)
    target_text = _FakeRawTargetText()
    target = _FakeRawTarget()

    out = texts._raw_create_paragraph(
        target, target_text, "ká ", ws_handle=1)

    assert out is not None
    assert out.Contents.text == "ká "
    assert out in target_text.ContentsOA.ParagraphsOS