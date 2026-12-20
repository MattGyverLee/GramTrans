"""Issue #480: Move CategoryRA drops must not vanish without a sink."""

from types import SimpleNamespace

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import (
    GrammarCategory,
    ReferenceAction,
    ReferenceDecision,
    SkipReason,
)


class _FailingSetCategoryOps:
    def SetCategory(self, analysis, category):
        raise RuntimeError("SetCategory refused")


def test_unresolved_category_link_uses_exec_skips_when_no_collector():
    plan = SimpleNamespace(
        source_guid="analysis-guid",
        category_decision=ReferenceDecision(
            action=ReferenceAction.LINK,
            target_item=None,
            source_item=SimpleNamespace(guid="pos-src", Name="Noun"),
            planned=True,
        ),
    )
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)

    wordforms._apply_category(
        plan, None, object(), object(), {}, None, {}, None, ctx=ctx)

    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "analysis-guid"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "CategoryRA" in sk.detail
    assert "unresolved planned link" in sk.detail


def test_set_category_failure_uses_exec_skips_when_no_collector():
    pos = SimpleNamespace(guid="pos-tgt", Name="Verb")
    plan = SimpleNamespace(
        source_guid="analysis-guid",
        category_decision=ReferenceDecision(
            action=ReferenceAction.LINK,
            target_item=pos,
            source_item=SimpleNamespace(guid="pos-src", Name="Verb"),
            planned=False,
        ),
    )
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    analysis = SimpleNamespace(CategoryRA=None)

    wordforms._apply_category(
        plan, None, analysis, _FailingSetCategoryOps(), {}, None, {}, None, ctx=ctx)

    assert analysis.CategoryRA is None
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert "category set failed in target" in sk.detail


def test_category_drop_still_uses_dropped_collector_when_present():
    pos = SimpleNamespace(guid="pos-tgt", Name="Verb")
    plan = SimpleNamespace(
        source_guid="analysis-guid",
        category_decision=ReferenceDecision(
            action=ReferenceAction.LINK,
            target_item=pos,
            source_item=SimpleNamespace(guid="pos-src", Name="Verb"),
            planned=False,
        ),
    )
    dropped = []
    analysis = SimpleNamespace(CategoryRA=None)

    wordforms._apply_category(
        plan, None, analysis, _FailingSetCategoryOps(), {}, None, {}, dropped)

    assert len(dropped) == 1
    assert dropped[0].owner_kind == "WfiAnalysis"
    assert dropped[0].field_name == "CategoryRA"
    assert dropped[0].reason == wordforms.CATEGORY_SET_FAILED_REASON