"""Issue #472: WfiGloss drops must not vanish without a sink."""

from types import SimpleNamespace

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import (
    AnalysisPlan,
    EvalVerdict,
    GlossPlan,
    GrammarCategory,
    SkipReason,
)


class _GlossOps:
    def __init__(self, *, create_result=None):
        self._create_result = create_result
        self.create_calls = 0

    def Create(self, analysis_obj, form, handle, guid=None):
        self.create_calls += 1
        return self._create_result


def _plan_with_gloss(gplan):
    return AnalysisPlan(
        source_guid="an-guid",
        wordform_form={"en": "word"},
        verdict=EvalVerdict.HUMAN_APPROVED,
        glosses=(gplan,),
    )


def test_gloss_create_failure_without_dropped_uses_exec_skips():
    gplan = GlossPlan(
        source_guid="gloss-guid",
        forms={"en": "gloss text"},
        verdict=EvalVerdict.HUMAN_APPROVED,
    )
    plan = _plan_with_gloss(gplan)
    target = SimpleNamespace(WfiGlosses=_GlossOps(create_result=None))
    exec_skips = []
    ctx = SimpleNamespace(_ws_map={"en": "en"}, _exec_skips=exec_skips)

    wordforms._apply_glosses(plan, target, object(), ctx, None)

    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "gloss-guid"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "gloss create failed" in sk.detail


def test_gloss_no_mappable_form_without_dropped_uses_exec_skips():
    gplan = GlossPlan(
        source_guid="gloss-guid",
        forms={},  # planned gloss with no usable form text
        verdict=EvalVerdict.HUMAN_APPROVED,
    )
    plan = _plan_with_gloss(gplan)
    target = SimpleNamespace(WfiGlosses=_GlossOps())
    exec_skips = []
    ctx = SimpleNamespace(_ws_map={}, _exec_skips=exec_skips)

    wordforms._apply_glosses(plan, target, object(), ctx, None)

    assert len(exec_skips) == 1
    assert "no mappable writing system" in exec_skips[0].detail
    assert target.WfiGlosses.create_calls == 0


def test_gloss_create_failure_still_records_drop_when_collector_present():
    gplan = GlossPlan(
        source_guid="gloss-guid",
        forms={"en": "gloss text"},
        verdict=EvalVerdict.HUMAN_APPROVED,
    )
    plan = _plan_with_gloss(gplan)
    target = SimpleNamespace(WfiGlosses=_GlossOps(create_result=None))
    ctx = SimpleNamespace(_ws_map={"en": "en"})
    dropped = []

    wordforms._apply_glosses(plan, target, object(), ctx, dropped)

    assert len(dropped) == 1
    assert dropped[0].field_name == "Create"
    assert dropped[0].owner_guid == "gloss-guid"