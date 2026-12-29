"""Issue #896: WfiGloss SetForm failures must reach dropped / exec_skips."""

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
    def __init__(self, *, fail_text=None):
        self._fail_text = fail_text
        self.create_calls = 0

    def Create(self, analysis_obj, form, handle, guid=None):
        self.create_calls += 1
        return SimpleNamespace(guid=guid)

    def SetForm(self, gloss, text, handle):
        if self._fail_text is not None and text == self._fail_text:
            raise RuntimeError("SetForm boom")


def _plan_with_gloss(gplan):
    return AnalysisPlan(
        source_guid="an-guid",
        wordform_form={"en": "word"},
        verdict=EvalVerdict.HUMAN_APPROVED,
        glosses=(gplan,),
    )


def test_gloss_setform_failure_without_dropped_uses_exec_skips():
    gplan = GlossPlan(
        source_guid="gloss-guid",
        forms={"en": "gloss-en", "fr": "gloss-fr-boom"},
        verdict=EvalVerdict.HUMAN_APPROVED,
    )
    plan = _plan_with_gloss(gplan)
    target = SimpleNamespace(
        WfiGlosses=_GlossOps(fail_text="gloss-fr-boom"),
    )
    exec_skips = []
    ctx = SimpleNamespace(
        _ws_map={"en": "en", "fr": "fr"},
        _exec_skips=exec_skips,
    )

    wordforms._apply_glosses(plan, target, object(), ctx, None)

    assert target.WfiGlosses.create_calls == 1
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "gloss-guid"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "gloss SetForm failed" in sk.detail


def test_gloss_setform_failure_still_records_drop_when_collector_present():
    gplan = GlossPlan(
        source_guid="gloss-guid",
        forms={"en": "ok", "de": "boom-text"},
        verdict=EvalVerdict.HUMAN_APPROVED,
    )
    plan = _plan_with_gloss(gplan)
    target = SimpleNamespace(WfiGlosses=_GlossOps(fail_text="boom-text"))
    ctx = SimpleNamespace(_ws_map={"en": "en", "de": "de"})
    dropped = []

    wordforms._apply_glosses(plan, target, object(), ctx, dropped)

    assert len(dropped) == 1
    assert dropped[0].owner_kind == "WfiGloss"
    assert dropped[0].field_name == "Form"
    assert dropped[0].item_name == "de"
    assert "SetForm failed" in dropped[0].reason