"""Issue #474: WfiAnalysis create drops must not vanish without a sink."""

from types import SimpleNamespace

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import AnalysisPlan, GrammarCategory, SkipReason


class _WfOps:
    def __init__(self, wordform):
        self._wordform = wordform

    def Find(self, form, handle):
        return self._wordform

    def Create(self, form, handle, guid=None):
        return self._wordform


class _WaOps:
    def Create(self, wordform, guid=None):
        return None


class _Target:
    def __init__(self):
        self._wordform = SimpleNamespace(guid="wf-target")
        self.Wordforms = _WfOps(self._wordform)
        self.WfiAnalyses = _WaOps()
        self.Ws = SimpleNamespace(GetAll=lambda: [])


def test_analysis_create_failure_without_dropped_uses_exec_skips():
    target = _Target()
    plan = AnalysisPlan(
        source_guid="analysis-guid",
        wordform_form={1: "dog"},
        wordform_guid="wf-source",
    )
    exec_skips = []
    ctx = SimpleNamespace(
        _exec_skips=exec_skips,
        _ws_map={},
        _wf_analysis_map={},
        _wf_wordform_map={},
        _wf_analysis_fp_index={},
    )

    wordforms.apply_analyses([plan], None, target, ctx, tag=object(), resolver_cache={}, dropped=None)

    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "analysis-guid"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "WfiAnalysis.Create" in sk.detail
    assert "analysis create failed" in sk.detail


def test_analysis_create_failure_still_records_drop_when_collector_present():
    target = _Target()
    plan = AnalysisPlan(
        source_guid="analysis-guid",
        wordform_form={1: "dog"},
        wordform_guid="wf-source",
    )
    ctx = SimpleNamespace(
        _ws_map={},
        _wf_analysis_map={},
        _wf_wordform_map={},
        _wf_analysis_fp_index={},
    )
    dropped = []

    wordforms.apply_analyses([plan], None, target, ctx, tag=object(), resolver_cache={}, dropped=dropped)

    assert len(dropped) == 1
    assert dropped[0].owner_kind == "WfiAnalysis"
    assert dropped[0].field_name == "Create"
    assert dropped[0].reason == "analysis create failed"