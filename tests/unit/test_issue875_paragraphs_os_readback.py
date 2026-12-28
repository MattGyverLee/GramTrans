"""Issue #875: ParagraphsOS Add must read back and report failures."""

import sys
import types
from types import SimpleNamespace

import pytest

from gramtrans.Lib import texts
from gramtrans.Lib.models import (
    GrammarCategory,
    ParagraphPlan,
    SkipReason,
    TextTransferPlan,
)


class _SilentParagraphsOs:
    """Add returns without appending (silent LCM no-op shape)."""

    def Add(self, para):
        return None

    def __iter__(self):
        return iter(())


class _OkParagraphsOs:
    def __init__(self):
        self.items = []

    def Add(self, para):
        self.items.append(para)

    def __iter__(self):
        return iter(self.items)


class _RaisesParagraphsOs:
    def Add(self, para):
        raise RuntimeError("ParagraphsOS.Add rejected")

    def __iter__(self):
        return iter(())


class _FakePara:
    def __init__(self, guid="para-guid-1"):
        self.guid = guid
        self.Guid = guid
        self.Contents = None


class _FakeParaFactory:
    def Create(self, *args, **kwargs):
        return _FakePara()


def _install_module(name, module):
    original = sys.modules.get(name)
    sys.modules[name] = module
    return original


def _restore_module(name, original):
    if original is None:
        sys.modules.pop(name, None)
    else:
        sys.modules[name] = original


@pytest.fixture
def stub_paragraph_lcm():
    fake_lcm = types.ModuleType("SIL.LCModel")

    class IText:
        def __init__(self, text):
            self._text = text

        @property
        def ContentsOA(self):
            return self._text.ContentsOA

    fake_lcm.IText = IText
    fake_lcm.IStTxtParaFactory = lambda raw: raw
    fake_text = types.ModuleType("SIL.LCModel.Core.Text")
    fake_text.TsStringUtils = types.SimpleNamespace(
        MakeString=lambda content, ws: SimpleNamespace(text=content, ws_handle=ws),
    )
    sys.modules.setdefault("SIL", types.ModuleType("SIL"))
    sys.modules.setdefault("SIL.LCModel.Core", types.ModuleType("SIL.LCModel.Core"))
    orig_lcm = _install_module("SIL.LCModel", fake_lcm)
    orig_text = _install_module("SIL.LCModel.Core.Text", fake_text)
    fake_system = types.ModuleType("System")
    fake_system.Guid = type(
        "FakeGuid", (), {"Parse": staticmethod(lambda s: s)}
    )
    orig_sys = _install_module("System", fake_system)
    yield
    _restore_module("SIL.LCModel", orig_lcm)
    _restore_module("SIL.LCModel.Core.Text", orig_text)
    _restore_module("System", orig_sys)


def _target_with_paragraphs_os(paragraphs_os):
    contents = SimpleNamespace(ParagraphsOS=paragraphs_os)
    target_text = SimpleNamespace(ContentsOA=contents)
    return SimpleNamespace(
        GetFactory=lambda _iface: _FakeParaFactory(),
    ), target_text


def test_paragraphs_os_has_member_by_identity():
    para = _FakePara()
    oc = _OkParagraphsOs()
    oc.Add(para)
    ok, err = texts._paragraphs_os_has_member(oc, para, "para-guid-1")
    assert ok is True
    assert err is None


def test_paragraphs_os_has_member_by_guid():
    para = _FakePara("abc")
    oc = _SilentParagraphsOs()
    ok, err = texts._paragraphs_os_has_member(oc, para, "abc")
    assert ok is False
    assert err is None


def test_raw_create_silent_noop_returns_none(stub_paragraph_lcm):
    target, target_text = _target_with_paragraphs_os(_SilentParagraphsOs())
    failures = []
    out = texts._raw_create_paragraph(
        target, target_text, "hello", 1,
        guid="para-guid-1", _failure_out=failures)
    assert out is None
    assert failures[0].startswith("WRITE_FAILED:")
    assert "read-back" in failures[0]


def test_raw_create_add_exception_returns_none(stub_paragraph_lcm):
    target, target_text = _target_with_paragraphs_os(_RaisesParagraphsOs())
    failures = []
    out = texts._raw_create_paragraph(
        target, target_text, "", 1,
        guid="para-guid-1", _failure_out=failures)
    assert out is None
    assert "RuntimeError" in failures[0]


def test_raw_create_success_wires_collection(stub_paragraph_lcm):
    paragraphs_os = _OkParagraphsOs()
    target, target_text = _target_with_paragraphs_os(paragraphs_os)
    out = texts._raw_create_paragraph(
        target, target_text, "text", 2, guid="para-guid-1")
    assert out is not None
    assert paragraphs_os.items == [out]
    assert out.Contents.text == "text"


def test_apply_paragraph_write_failure_uses_exec_skips(stub_paragraph_lcm):
    target, target_text = _target_with_paragraphs_os(_SilentParagraphsOs())
    plan = TextTransferPlan(
        source_guid="text-g",
        title="t",
        paragraphs=(
            ParagraphPlan(source_guid="para-g", baseline={}, segments=()),
        ),
    )
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)

    class _ParaOps:
        def GetAll(self, _text):
            return []

    class _SegOps:
        pass

    already, created = texts._apply_paragraphs(
        plan,
        target=target,
        target_text=target_text,
        para_ops=_ParaOps(),
        seg_ops=_SegOps(),
        ctx=ctx,
        tag="gramtrans",
        ws_map={},
        tgt_id2h={},
        default_vern_handle=1,
        _wordforms=SimpleNamespace(apply_analyses=lambda *a, **k: None,
                                   apply_alignment=lambda *a, **k: None),
        apply_residue=lambda *a, **k: None,
        resolver_cache={},
        source=None,
        dropped=None,
    )

    assert already is False
    assert created == 0
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "WRITE_FAILED" in sk.detail