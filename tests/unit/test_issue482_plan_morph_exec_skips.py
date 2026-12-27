"""Issue #482 — Preview morph-bundle / needs-review drops reach exec_skips without dropped."""
from __future__ import annotations

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import EvalVerdict, GrammarCategory, SkipReason
from _fakes_texts import (
    FakeWS,
    FakeCmObject,
    FakeEvaluation,
    FakeAnalysis,
    FakeMorphBundle,
    FakeWordform,
    FakeSegment,
    FakeProject,
    FakeLangProject,
    FakeCtx,
)

WS_VERN = FakeWS("vern", 1, is_vernacular=True)
WS_EN = FakeWS("en", 2)


def _target():
    return FakeProject(ws_list=[WS_VERN, WS_EN], lang_project=FakeLangProject())


def _unresolved_setup():
    target = _target()
    source = FakeProject(ws_list=[WS_VERN, WS_EN])
    ctx = FakeCtx(source_handle=source, ws_map={}, copy_set={})
    ctx._exec_skips = []
    bundle = FakeMorphBundle(guid="mb-1", form={2: "dog"},
                             sense=FakeCmObject("sense-missing"))
    wf = FakeWordform(guid="wf-1", form_by_handle={2: "dogs"}, analyses=[
        FakeAnalysis("an-approved", human_eval=FakeEvaluation(approves=True),
                     morph_bundles=[bundle]),
    ])
    seg = FakeSegment(guid="seg-1", wordforms=(wf,))
    return target, source, ctx, seg, bundle


def test_unresolved_morph_ref_exec_skips_when_no_drop_collector():
    target, source, ctx, seg, _bundle = _unresolved_setup()
    wordforms.plan_analyses(seg, source, target, ctx, {}, None)
    sense_skips = [s for s in ctx._exec_skips if "SenseRA" in s.detail]
    assert len(sense_skips) == 1
    sk = sense_skips[0]
    assert sk.category == GrammarCategory.TEXTS
    assert sk.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "referent not copied" in sk.detail


def test_needs_review_verdict_exec_skips_when_no_drop_collector():
    target, source, ctx, seg, _bundle = _unresolved_setup()
    wordforms.plan_analyses(seg, source, target, ctx, {}, None)
    verdict_skips = [s for s in ctx._exec_skips if "verdict" in s.detail]
    assert len(verdict_skips) == 1
    assert "needs-review" in verdict_skips[0].detail


def test_unresolved_morph_ref_still_uses_drop_collector():
    target, source, ctx, seg, bundle = _unresolved_setup()
    ctx._exec_skips = None  # collector path; wired exec_skips wins (#733)
    dropped: list = []
    analysis = seg.wordforms[0].analyses[0]
    wordforms.plan_morph_bundles(analysis, target, ctx, dropped)
    assert len(dropped) == 1
    assert dropped[0].field_name == "SenseRA"
    assert dropped[0].item_name == "dog"
    assert ctx._exec_skips is None


def test_plan_analyses_dropped_regression_unchanged():
    target, source, ctx, seg, _bundle = _unresolved_setup()
    ctx._exec_skips = None  # collector path; wired exec_skips wins (#733)
    dropped: list = []
    plans = wordforms.plan_analyses(seg, source, target, ctx, {}, dropped)
    assert plans[0].needs_review is True
    assert len([d for d in dropped if d.field_name == "verdict"]) == 1
    assert len([d for d in dropped if d.field_name == "SenseRA"]) == 1