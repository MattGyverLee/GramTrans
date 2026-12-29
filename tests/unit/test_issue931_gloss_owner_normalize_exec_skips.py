"""Issue #931: gloss Owner read failures must reach exec_skips / dropped."""

import sys
from types import SimpleNamespace

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import GrammarCategory, SkipReason


def test_gloss_owner_read_failure_uses_exec_skips(monkeypatch):
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    token = SimpleNamespace(guid="gl-1", Guid="gl-1")

    class _IWfiAnalysis:
        def __init__(self, _obj):
            raise TypeError("not a bare analysis token")

    class _IWfiGloss:
        def __init__(self, _obj):
            pass

        @property
        def Owner(self):
            raise RuntimeError("Owner refused")

    fake_lcm = SimpleNamespace(IWfiAnalysis=_IWfiAnalysis, IWfiGloss=_IWfiGloss)
    monkeypatch.setitem(sys.modules, "SIL.LCModel", fake_lcm)
    monkeypatch.setattr(wordforms, "_is_dotnet_object", lambda _o: True)

    out = wordforms._normalize_token_to_analysis(token, dropped=None, ctx=ctx)

    assert out is None
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "gl-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "Owner" in sk.detail
    assert "Owner refused" in sk.detail


def test_gloss_owner_read_failure_records_drop(monkeypatch):
    ctx = SimpleNamespace()
    token = SimpleNamespace(guid="gl-2", Guid="gl-2")
    dropped = []

    class _IWfiAnalysis:
        def __init__(self, _obj):
            raise TypeError("nope")

    class _IWfiGloss:
        def __init__(self, _obj):
            pass

        @property
        def Owner(self):
            raise OSError("owner unreadable")

    fake_lcm = SimpleNamespace(IWfiAnalysis=_IWfiAnalysis, IWfiGloss=_IWfiGloss)
    monkeypatch.setitem(sys.modules, "SIL.LCModel", fake_lcm)
    monkeypatch.setattr(wordforms, "_is_dotnet_object", lambda _o: True)

    out = wordforms._normalize_token_to_analysis(token, dropped=dropped, ctx=ctx)

    assert out is None
    assert len(dropped) == 1
    assert dropped[0].owner_kind == "WfiGloss"
    assert dropped[0].field_name == "Owner"
    assert "owner unreadable" in dropped[0].reason


def test_non_gloss_token_still_silent_without_report(monkeypatch):
    """Punctuation / wordform tokens must not emit drops when not a gloss."""
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    token = SimpleNamespace(guid="punct-1", is_analysis=False)

    class _IWfiAnalysis:
        def __init__(self, _obj):
            raise TypeError("nope")

    class _IWfiGloss:
        def __init__(self, _obj):
            raise TypeError("not gloss")

    fake_lcm = SimpleNamespace(IWfiAnalysis=_IWfiAnalysis, IWfiGloss=_IWfiGloss)
    monkeypatch.setitem(sys.modules, "SIL.LCModel", fake_lcm)
    monkeypatch.setattr(wordforms, "_is_dotnet_object", lambda _o: True)

    out = wordforms._normalize_token_to_analysis(token, dropped=None, ctx=ctx)

    assert out is None
    assert exec_skips == []