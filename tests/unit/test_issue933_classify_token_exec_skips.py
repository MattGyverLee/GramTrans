"""Issue #933: ClassName read failures must not silently become punctuation."""

import sys
import types
from types import SimpleNamespace

import pytest

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import AlignmentTokenKind, GrammarCategory, SkipReason


class _LiveShapedToken:
    """Simulates a live LCM proxy without a Python ``ClassName`` attribute."""

    def __init__(self, guid: str):
        self.Guid = guid


@pytest.fixture
def lcm_module():
    fake = types.ModuleType("SIL.LCModel")

    class ICmObject:
        def __init__(self, _tok):
            raise RuntimeError("ClassName refused")

    class IWfiAnalysis:
        def __init__(self, _tok):
            raise ValueError("not analysis")

    class IWfiGloss:
        def __init__(self, _tok):
            pass

    class IWfiWordform:
        def __init__(self, _tok):
            raise ValueError("not wf")

    class IPunctuationForm:
        def __init__(self, _tok):
            raise ValueError("not punct")

    fake.ICmObject = ICmObject
    fake.IWfiAnalysis = IWfiAnalysis
    fake.IWfiGloss = IWfiGloss
    fake.IWfiWordform = IWfiWordform
    fake.IPunctuationForm = IPunctuationForm

    original = sys.modules.get("SIL.LCModel")
    sys.modules["SIL.LCModel"] = fake
    try:
        yield fake
    finally:
        if original is None:
            sys.modules.pop("SIL.LCModel", None)
        else:
            sys.modules["SIL.LCModel"] = original


def test_classname_read_failure_reports_exec_skips_and_falls_back_to_gloss(
        lcm_module, monkeypatch):
    token = _LiveShapedToken("gloss-guid-1")
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    monkeypatch.setattr(wordforms, "_is_dotnet_object", lambda o: o is token)

    kind = wordforms._classify_token(
        object(), token, dropped=None, ctx=ctx, segment_guid="seg-9")

    assert kind is AlignmentTokenKind.ANALYSIS
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "seg-9"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "ClassName" in sk.detail
    assert "ClassName refused" in sk.detail


def test_classname_read_failure_still_uses_dropped_collector(
        lcm_module, monkeypatch):
    token = _LiveShapedToken("tok-2")
    dropped = []

    class ICmObject:
        def __init__(self, _tok):
            raise OSError("ICmObject gone")

    def _cast_fail(_tok):
        raise ValueError("no cast")

    lcm_module.ICmObject = ICmObject
    lcm_module.IWfiAnalysis = _cast_fail
    lcm_module.IWfiGloss = _cast_fail
    lcm_module.IWfiWordform = _cast_fail
    lcm_module.IPunctuationForm = _cast_fail
    monkeypatch.setattr(wordforms, "_is_dotnet_object", lambda o: o is token)

    kind = wordforms._classify_token(
        object(), token, dropped=dropped, ctx=None, segment_guid="seg-10")

    assert kind is AlignmentTokenKind.PUNCTUATION
    assert len(dropped) == 1
    assert dropped[0].owner_kind == "Segment"
    assert dropped[0].field_name == "ClassName"
    assert "ICmObject gone" in dropped[0].reason


def test_plan_alignment_wires_analysis_guid_when_classname_fails_on_gloss(
        lcm_module, monkeypatch):
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips, source_handle=object())
    token = _LiveShapedToken("gloss-guid-3")
    segment = SimpleNamespace(guid="seg-11", Guid="seg-11", analyses_rs=[token])
    ctx.source_handle = SimpleNamespace(Segments=SimpleNamespace(
        GetAnalyses=lambda *_a, **_k: []))

    norm_analysis = SimpleNamespace(guid="analysis-guid-3", Guid="analysis-guid-3")
    monkeypatch.setattr(wordforms, "_is_dotnet_object", lambda o: o is token)
    monkeypatch.setattr(
        wordforms, "_normalize_token_to_analysis",
        lambda _t, **_kw: norm_analysis)

    out = wordforms.plan_alignment(segment, ctx, None)

    assert len(out) == 1
    assert out[0].kind is AlignmentTokenKind.ANALYSIS
    assert out[0].source_guid == "analysis-guid-3"
    assert exec_skips