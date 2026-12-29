"""Issue #906: plan_alignment GetAnalyses failures must reach exec_skips."""

from types import SimpleNamespace

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import GrammarCategory, SkipReason


def test_get_analyses_failure_uses_exec_skips_when_no_fallback():
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips, source_handle=object())
    segment = SimpleNamespace(guid="seg-1", Guid="seg-1")
    ctx.source_handle = SimpleNamespace(
        Segments=SimpleNamespace(
            GetAnalyses=lambda *_a, **_k: (_ for _ in ()).throw(
                RuntimeError("GetAnalyses refused")),
        ),
    )

    out = wordforms.plan_alignment(segment, ctx, None)

    assert out == []
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "seg-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "AnalysesRS" in sk.detail
    assert "GetAnalyses refused" in sk.detail


def test_get_analyses_failure_falls_back_to_analyses_rs_without_skip():
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips, source_handle=object())
    token = SimpleNamespace(guid="an-1", Guid="an-1", ClassName="WfiAnalysis")
    segment = SimpleNamespace(
        guid="seg-2", Guid="seg-2", analyses_rs=[token])
    ctx.source_handle = SimpleNamespace(
        Segments=SimpleNamespace(
            GetAnalyses=lambda *_a, **_k: (_ for _ in ()).throw(
                ValueError("primary read failed")),
        ),
    )

    out = wordforms.plan_alignment(segment, ctx, None)

    assert len(out) == 1
    assert out[0].source_guid == "an-1"
    assert exec_skips == []


def test_get_analyses_failure_still_uses_drop_collector():
    dropped: list = []
    ctx = SimpleNamespace(_exec_skips=None, source_handle=object())
    segment = SimpleNamespace(guid="seg-3", Guid="seg-3")
    ctx.source_handle = SimpleNamespace(
        Segments=SimpleNamespace(
            GetAnalyses=lambda *_a, **_k: (_ for _ in ()).throw(OSError("gone")),
        ),
    )

    out = wordforms.plan_alignment(segment, ctx, dropped)

    assert out == []
    assert len(dropped) == 1
    assert dropped[0].field_name == "AnalysesRS"
    assert "gone" in dropped[0].reason