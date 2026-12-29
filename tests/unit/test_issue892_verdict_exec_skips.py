"""Issue #892: human verdict writes must reach dropped / exec_skips."""

from __future__ import annotations

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import EvalVerdict, GrammarCategory, SkipReason
from _fakes_texts import (
    FakeWS,
    FakeEvaluation,
    FakeAnalysis,
    FakeWordform,
    FakeSegment,
    FakeProject,
    FakeLangProject,
    FakeCtx,
)

WS_VERN = FakeWS("vern", 1, is_vernacular=True)
WS_EN = FakeWS("en", 2)


class _WaOpsApproveFails:
    def __init__(self, inner):
        self._inner = inner

    def __getattr__(self, name):
        return getattr(self._inner, name)

    def ApproveAnalysis(self, a):
        raise RuntimeError("ApproveAnalysis boom")

    def RejectAnalysis(self, a):
        return self._inner.RejectAnalysis(a)


class _WaOpsRejectFails(_WaOpsApproveFails):
    def ApproveAnalysis(self, a):
        return self._inner.ApproveAnalysis(a)

    def RejectAnalysis(self, a):
        raise RuntimeError("RejectAnalysis boom")


def _apply_one(verdict_approves: bool, wa_ops):
    source = FakeProject(ws_list=[WS_VERN, WS_EN])
    target = FakeProject(ws_list=[WS_VERN, WS_EN], lang_project=FakeLangProject())
    target.WfiAnalyses = wa_ops
    analyses = [
        FakeAnalysis(
            "an-1",
            human_eval=FakeEvaluation(approves=verdict_approves),
        ),
    ]
    wf = FakeWordform(guid="wf-1", form_by_handle={2: "dogs"}, analyses=analyses)
    seg = FakeSegment(guid="seg-1", wordforms=(wf,))
    ctx = FakeCtx(source_handle=source, ws_map={})
    wordforms.apply_agent(wordforms.plan_agent(target, ctx), target, ctx)
    plans = wordforms.plan_analyses(seg, source, target, ctx, {}, [])
    return plans, source, target, ctx


def test_approve_failure_sinks_to_dropped():
    base = FakeProject(ws_list=[WS_VERN, WS_EN], lang_project=FakeLangProject()).WfiAnalyses
    wa_ops = _WaOpsApproveFails(base)
    _plans, source, target, ctx = _apply_one(True, wa_ops)
    dropped = []
    wordforms.apply_analyses(
        _plans, source, target, ctx, tag=object(),
        resolver_cache={}, dropped=dropped)
    assert len(dropped) == 1
    assert dropped[0].field_name == "EvaluationsRC"
    assert "ApproveAnalysis failed" in dropped[0].reason


def test_reject_failure_sinks_to_exec_skips():
    base = FakeProject(ws_list=[WS_VERN, WS_EN], lang_project=FakeLangProject()).WfiAnalyses
    wa_ops = _WaOpsRejectFails(base)
    plans, source, target, ctx = _apply_one(False, wa_ops)
    ctx._exec_skips = []
    wordforms.apply_analyses(
        plans, source, target, ctx, tag=object(),
        resolver_cache={}, dropped=None)
    verdict_skips = [s for s in ctx._exec_skips if "EvaluationsRC" in s.detail]
    assert len(verdict_skips) == 1
    sk = verdict_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "an-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "RejectAnalysis failed" in sk.detail