"""Issue #942: IWfiAnalysis cast read failures must reach exec_skips / dropped."""

import sys
from types import SimpleNamespace

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import GrammarCategory, SkipReason


def test_analysis_cast_read_failure_uses_exec_skips(monkeypatch):
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    token = SimpleNamespace(guid="an-1", Guid="an-1")

    class _IWfiAnalysis:
        def __init__(self, _obj):
            raise RuntimeError("Analysis cast refused")

    class _IWfiGloss:
        def __init__(self, _obj):
            raise TypeError("not gloss")

    fake_lcm = SimpleNamespace(IWfiAnalysis=_IWfiAnalysis, IWfiGloss=_IWfiGloss)
    monkeypatch.setitem(sys.modules, "SIL.LCModel", fake_lcm)
    monkeypatch.setattr(wordforms, "_is_dotnet_object", lambda _o: True)

    out = wordforms._normalize_token_to_analysis(token, dropped=None, ctx=ctx)

    assert out is None
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "an-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "IWfiAnalysis" in sk.detail
    assert "Analysis cast refused" in sk.detail


def test_analysis_cast_read_failure_records_drop_when_wired(monkeypatch):
    ctx = SimpleNamespace()
    token = SimpleNamespace(guid="an-2", Guid="an-2")
    dropped = []

    class _IWfiAnalysis:
        def __init__(self, _obj):
            raise OSError("cast unreadable")

    class _IWfiGloss:
        def __init__(self, _obj):
            raise TypeError("not gloss")

    fake_lcm = SimpleNamespace(IWfiAnalysis=_IWfiAnalysis, IWfiGloss=_IWfiGloss)
    monkeypatch.setitem(sys.modules, "SIL.LCModel", fake_lcm)
    monkeypatch.setattr(wordforms, "_is_dotnet_object", lambda _o: True)

    out = wordforms._normalize_token_to_analysis(token, dropped=dropped, ctx=ctx)

    assert out is None
    assert len(dropped) == 1
    assert dropped[0].owner_kind == "WfiAnalysis"
    assert dropped[0].field_name == "IWfiAnalysis"
    assert "cast unreadable" in dropped[0].reason


def test_non_analysis_type_error_still_tries_gloss_without_report(monkeypatch):
    """Wrong-type analysis cast (TypeError) must fall through to gloss ladder."""
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    token = SimpleNamespace(guid="gl-1", Guid="gl-1")
    owner = object()

    class _IWfiAnalysis:
        def __init__(self, arg):
            if arg is owner:
                return
            raise TypeError("not analysis")

    class _IWfiGloss:
        def __init__(self, _obj):
            pass

        @property
        def Owner(self):
            return owner

    fake_lcm = SimpleNamespace(IWfiAnalysis=_IWfiAnalysis, IWfiGloss=_IWfiGloss)
    monkeypatch.setitem(sys.modules, "SIL.LCModel", fake_lcm)
    monkeypatch.setattr(wordforms, "_is_dotnet_object", lambda _o: True)

    out = wordforms._normalize_token_to_analysis(token, dropped=None, ctx=ctx)

    assert out is not None
    assert isinstance(out, _IWfiAnalysis)
    assert exec_skips == []