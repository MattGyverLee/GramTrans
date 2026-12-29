"""Issue #915: plan_analyses GetAnalyses failures must reach exec_skips."""

from types import SimpleNamespace

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import GrammarCategory, SkipReason
from _fakes_texts import (
    FakeWS,
    FakeAnalysis,
    FakeEvaluation,
    FakeWordform,
    FakeProject,
    FakeLangProject,
    FakeCtx,
)

WS_VERN = FakeWS("vern", 1, is_vernacular=True)


def test_get_analyses_failure_uses_exec_skips_when_no_fallback():
    exec_skips = []
    ctx = SimpleNamespace(
        _exec_skips=exec_skips,
        source_handle=SimpleNamespace(
            Segments=SimpleNamespace(
                GetAnalyses=lambda *_a, **_k: (_ for _ in ()).throw(
                    RuntimeError("GetAnalyses refused")),
            ),
            Wordforms=SimpleNamespace(GetForm=lambda *_a, **_k: ""),
        ),
    )
    segment = SimpleNamespace(guid="seg-1", Guid="seg-1")

    out = wordforms.plan_analyses(
        segment, ctx.source_handle, object(), ctx, {}, None)

    assert out == []
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "seg-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "AnalysesRS" in sk.detail
    assert "GetAnalyses refused" in sk.detail


def test_get_analyses_failure_falls_back_to_analyses_rs_without_skip():
    analysis = FakeAnalysis("an-1", human_eval=FakeEvaluation(approves=True))
    wf = FakeWordform(
        guid="wf-1", form_by_handle={1: "dogs"}, analyses=[analysis])
    analysis._owner_wordform = wf
    segment = SimpleNamespace(
        guid="seg-2", Guid="seg-2", analyses_rs=[analysis])
    source = FakeProject(ws_list=[WS_VERN])
    source.Segments = SimpleNamespace(
        GetAnalyses=lambda *_a, **_k: (_ for _ in ()).throw(
            ValueError("primary read failed")),
    )
    target = FakeProject(ws_list=[WS_VERN], lang_project=FakeLangProject())
    exec_skips = []
    ctx = FakeCtx(source_handle=source, ws_map={})
    ctx._exec_skips = exec_skips

    out = wordforms.plan_analyses(segment, source, target, ctx, {}, None)

    assert len(out) == 1
    assert out[0].source_guid == "an-1"
    assert exec_skips == []


def test_get_analyses_failure_records_drop_when_collector_present():
    dropped: list = []
    source = SimpleNamespace(
        Segments=SimpleNamespace(
            GetAnalyses=lambda *_a, **_k: (_ for _ in ()).throw(OSError("gone")),
        ),
        Wordforms=SimpleNamespace(GetForm=lambda *_a, **_k: ""),
    )
    segment = SimpleNamespace(guid="seg-3", Guid="seg-3")

    out = wordforms.plan_analyses(segment, source, object(), FakeCtx(), {}, dropped)

    assert out == []
    assert len(dropped) == 1
    assert dropped[0].field_name == "AnalysesRS"
    assert "gone" in dropped[0].reason