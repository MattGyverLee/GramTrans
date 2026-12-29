"""Issue #919: GetOwningWordform failures must reach exec_skips (plan_analyses walk)."""

from types import SimpleNamespace

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import GrammarCategory, EvalVerdict, SkipReason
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


class _GlossSegmentToken:
    """Gloss-shaped AnalysesRS token (offline IWfiGloss stand-in)."""

    def __init__(self, guid, owning_analysis):
        self.guid = guid
        self.Guid = guid
        self.ClassName = "WfiGloss"
        self.owning_analysis = owning_analysis


def test_get_owning_wordform_failure_uses_exec_skips(monkeypatch):
    monkeypatch.setattr(wordforms, "_human_evaluation", lambda *_a, **_k: object())
    analysis = FakeAnalysis("an-1", human_eval=FakeEvaluation(approves=True))
    gloss_tok = _GlossSegmentToken("g-1", analysis)
    segment = SimpleNamespace(
        guid="seg-1", Guid="seg-1", analyses_rs=[gloss_tok])
    source = FakeProject(ws_list=[WS_VERN])
    source.Segments = SimpleNamespace(
        GetAnalyses=lambda _s: list(segment.analyses_rs))
    source.WfiAnalyses = SimpleNamespace(
        GetOwningWordform=lambda *_a, **_k: (_ for _ in ()).throw(
            RuntimeError("GetOwningWordform refused")),
    )
    source.Wordforms = SimpleNamespace(GetForm=lambda *_a, **_k: "")
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips, source_handle=source)

    out = wordforms.plan_analyses(segment, source, object(), ctx, {}, None)

    assert out == []
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "seg-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "OwningWordform" in sk.detail
    assert "GetOwningWordform refused" in sk.detail


def test_get_owning_wordform_success_plans_analysis():
    analysis = FakeAnalysis("an-2", human_eval=FakeEvaluation(approves=True))
    wf = FakeWordform(
        guid="wf-2", form_by_handle={1: "cats"}, analyses=[])
    analysis._owner_wordform = wf
    gloss_tok = _GlossSegmentToken("g-2", analysis)
    segment = SimpleNamespace(
        guid="seg-2", Guid="seg-2", analyses_rs=[gloss_tok])
    source = FakeProject(ws_list=[WS_VERN])
    source.Segments = SimpleNamespace(
        GetAnalyses=lambda _s: list(segment.analyses_rs))
    target = FakeProject(ws_list=[WS_VERN], lang_project=FakeLangProject())
    ctx = FakeCtx(source_handle=source, ws_map={})

    plans = wordforms.plan_analyses(segment, source, target, ctx, {}, [])

    assert len(plans) == 1
    assert plans[0].source_guid == "an-2"
    assert plans[0].verdict == EvalVerdict.HUMAN_APPROVED


def test_get_owning_wordform_failure_reports_to_dropped(monkeypatch):
    monkeypatch.setattr(wordforms, "_human_evaluation", lambda *_a, **_k: object())
    analysis = FakeAnalysis("an-3", human_eval=FakeEvaluation(approves=True))
    gloss_tok = _GlossSegmentToken("g-3", analysis)
    segment = SimpleNamespace(
        guid="seg-3", Guid="seg-3", analyses_rs=[gloss_tok])
    source = FakeProject(ws_list=[WS_VERN])
    source.Segments = SimpleNamespace(
        GetAnalyses=lambda _s: list(segment.analyses_rs))
    source.WfiAnalyses = SimpleNamespace(
        GetOwningWordform=lambda *_a, **_k: (_ for _ in ()).throw(OSError("disk")),
    )
    source.Wordforms = SimpleNamespace(GetForm=lambda *_a, **_k: "")
    dropped = []
    ctx = SimpleNamespace(source_handle=source)

    out = wordforms.plan_analyses(segment, source, object(), ctx, {}, dropped)

    assert out == []
    assert len(dropped) == 1
    assert dropped[0].owner_guid == "seg-3"
    assert dropped[0].field_name == "OwningWordform"
    assert dropped[0].item_guid == "an-3"
    assert "disk" in dropped[0].reason


class _BareWordformToken:
    is_analysis = False

    def __init__(self, guid):
        self.guid = guid
        self.Guid = guid


def test_bare_wordform_get_owning_wordform_failure_still_yields_without_skip():
    """Punctuation/bare-wordform tokens still bucket as themselves when lookup fails."""
    tok = _BareWordformToken("wf-bare")
    segment = SimpleNamespace(guid="seg-4", Guid="seg-4", analyses_rs=[tok])
    source = FakeProject(ws_list=[WS_VERN])
    source.Segments = SimpleNamespace(
        GetAnalyses=lambda _s: list(segment.analyses_rs))
    source.WfiAnalyses = SimpleNamespace(
        GetOwningWordform=lambda *_a, **_k: (_ for _ in ()).throw(
            ValueError("no owner for punctuation")),
    )
    source.Wordforms = SimpleNamespace(GetForm=lambda *_a, **_k: "")
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips, source_handle=source)

    out = wordforms.plan_analyses(segment, source, object(), ctx, {}, None)

    assert out == []
    assert exec_skips == []