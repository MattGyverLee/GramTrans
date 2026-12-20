"""Issue #478: wordform find/create drops must not vanish without a sink."""

from types import SimpleNamespace

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import AnalysisPlan, GrammarCategory, SkipReason


class _WfOpsFindOnly:
    def Find(self, form, handle):
        return None

    def Create(self, form, handle, guid=None):
        return None


class _WfOpsNoForm:
    def Find(self, form, handle):
        return None

    def Create(self, form, handle, guid=None):
        raise AssertionError("Create must not run when form is unmappable")


def test_unmappable_wordform_form_uses_exec_skips_when_no_collector():
    plan = AnalysisPlan(
        source_guid="analysis-guid",
        wordform_form={},
        wordform_guid="wf-source",
    )
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)

    out = wordforms._find_or_create_wordform(
        plan, _WfOpsNoForm(), {}, {1: 1}, None, ctx=ctx)

    assert out is None
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "wf-source"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "WfiWordform.Form" in sk.detail
    assert "no mappable writing system" in sk.detail


def test_wordform_create_failure_uses_exec_skips_when_no_collector():
    plan = AnalysisPlan(
        source_guid="analysis-guid",
        wordform_form={1: "dog"},
        wordform_guid="wf-source",
    )
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)

    out = wordforms._find_or_create_wordform(
        plan, _WfOpsFindOnly(), {}, {1: 1}, None, ctx=ctx)

    assert out is None
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert "WfiWordform.Create" in sk.detail
    assert "wordform create failed" in sk.detail


def test_wordform_failures_still_use_dropped_collector_when_present():
    plan = AnalysisPlan(
        source_guid="analysis-guid",
        wordform_form={1: "dog"},
        wordform_guid="wf-source",
    )
    dropped = []

    wordforms._find_or_create_wordform(
        plan, _WfOpsFindOnly(), {}, {1: 1}, dropped)

    assert len(dropped) == 1
    assert dropped[0].owner_kind == "WfiWordform"
    assert dropped[0].field_name == "Create"
    assert dropped[0].reason == "wordform create failed"