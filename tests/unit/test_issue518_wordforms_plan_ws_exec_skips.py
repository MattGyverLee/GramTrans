"""Issue #518 — plan-time FR-020 capture_per_ws must reach exec_skips without dropped."""

from __future__ import annotations

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import GrammarCategory, SkipReason
from _fakes_texts import (
    FakeWS,
    FakeAnalysis,
    FakeEvaluation,
    FakeGloss,
    FakeMorphBundle,
    FakeWordform,
    FakeSegment,
    FakeProject,
    FakeCtx,
)

WS_VERN = FakeWS("vern", 1, is_vernacular=True)
WS_EN = FakeWS("en", 2)


def _ws_gate_setup():
    """Source has 'en' form; ws_map sends en→fr but target inventory has no fr."""
    source = FakeProject(ws_list=[WS_VERN, WS_EN])
    target = FakeProject(ws_list=[WS_VERN])
    ctx = FakeCtx(source_handle=source, ws_map={"en": "fr"})
    ctx._exec_skips = []
    return source, target, ctx


def test_plan_analyses_wordform_form_ws_drop_uses_exec_skips():
    source, target, ctx = _ws_gate_setup()
    wf = FakeWordform(
        guid="wf-1",
        form_by_handle={2: "dogs"},
        analyses=[
            FakeAnalysis("an-1", human_eval=FakeEvaluation(approves=True)),
        ],
    )
    seg = FakeSegment(guid="seg-1", wordforms=(wf,))

    wordforms.plan_analyses(seg, source, target, ctx, {}, None)

    form_skips = [s for s in ctx._exec_skips if "Form" in s.detail]
    assert len(form_skips) == 1
    sk = form_skips[0]
    assert sk.category == GrammarCategory.TEXTS
    assert sk.source_guid == "wf-1"
    assert sk.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "writing system not mapped" in sk.detail


def test_plan_glosses_form_ws_drop_uses_exec_skips():
    source, target, ctx = _ws_gate_setup()
    gloss = FakeGloss(
        guid="gl-1",
        forms={2: "meaning"},
        human_eval=FakeEvaluation(approves=True),
    )
    analysis = FakeAnalysis(
        "an-1",
        human_eval=FakeEvaluation(approves=True),
        glosses=[gloss],
    )

    wordforms.plan_glosses(analysis, source, target, ctx, None)

    assert len(ctx._exec_skips) == 1
    assert ctx._exec_skips[0].source_guid == "gl-1"
    assert "writing system not mapped" in ctx._exec_skips[0].detail


def test_plan_morph_bundles_form_ws_drop_uses_exec_skips():
    source, target, ctx = _ws_gate_setup()
    bundle = FakeMorphBundle(guid="mb-1", form={2: "dog"})

    wordforms.plan_morph_bundles(
        FakeAnalysis("an-1", morph_bundles=[bundle]),
        target,
        ctx,
        None,
    )

    assert len(ctx._exec_skips) == 1
    assert ctx._exec_skips[0].source_guid == "mb-1"
    assert "writing system not mapped" in ctx._exec_skips[0].detail


def test_plan_analyses_still_appends_drop_collector():
    source, target, ctx = _ws_gate_setup()
    ctx._exec_skips = None  # collector path; wired exec_skips wins (#733)
    dropped: list = []
    wf = FakeWordform(
        guid="wf-2",
        form_by_handle={2: "cats"},
        analyses=[
            FakeAnalysis("an-2", human_eval=FakeEvaluation(approves=True)),
        ],
    )
    seg = FakeSegment(guid="seg-2", wordforms=(wf,))

    wordforms.plan_analyses(seg, source, target, ctx, {}, dropped)

    assert len(dropped) == 1
    assert dropped[0].field_name == "Form"
    assert dropped[0].reason == "writing system not mapped"
    assert ctx._exec_skips is None