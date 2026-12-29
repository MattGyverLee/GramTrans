"""Issue #894: spelling status writes must reach dropped / exec_skips."""

from types import SimpleNamespace

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import AnalysisPlan, GrammarCategory, SkipReason


class _WfOps:
    def __init__(self, wordform, *, fail_set=False):
        self._wordform = wordform
        self._fail_set = fail_set

    def Find(self, form, handle):
        return self._wordform

    def Create(self, form, handle, guid=None):
        return self._wordform

    def SetSpellingStatus(self, wf, status):
        if self._fail_set:
            raise RuntimeError("spelling status write refused")
        wf.spelling = status


class _WaOps:
    def __init__(self, analysis):
        self._analysis = analysis

    def Create(self, wordform, guid=None):
        return self._analysis


class _Target:
    def __init__(self, *, fail_spelling=False):
        self._wordform = SimpleNamespace(guid="wf-target", spelling=None)
        self._analysis = SimpleNamespace(guid="an-target")
        self.Wordforms = _WfOps(self._wordform, fail_set=fail_spelling)
        self.WfiAnalyses = _WaOps(self._analysis)
        self.WfiMorphBundles = None
        self.WfiGlosses = None
        self.Ws = SimpleNamespace(GetAll=lambda: [])


def _plan():
    return AnalysisPlan(
        source_guid="analysis-guid",
        wordform_form={1: "dog"},
        wordform_guid="wf-source",
        spelling_status="CORRECT",
    )


def test_spelling_status_failure_without_dropped_uses_exec_skips():
    target = _Target(fail_spelling=True)
    exec_skips = []
    ctx = SimpleNamespace(
        _exec_skips=exec_skips,
        _ws_map={1: 1},
        _wf_analysis_map={},
        _wf_wordform_map={},
        _wf_analysis_fp_index={},
    )

    wordforms.apply_analyses(
        [_plan()], None, target, ctx, tag=object(), resolver_cache={}, dropped=None)

    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "wf-source"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "WfiWordform.SpellingStatus" in sk.detail
    assert "SetSpellingStatus failed" in sk.detail


def test_spelling_status_failure_still_records_drop_when_collector_present():
    target = _Target(fail_spelling=True)
    ctx = SimpleNamespace(
        _ws_map={1: 1},
        _wf_analysis_map={},
        _wf_wordform_map={},
        _wf_analysis_fp_index={},
    )
    dropped = []

    wordforms.apply_analyses(
        [_plan()], None, target, ctx, tag=object(), resolver_cache={}, dropped=dropped)

    assert len(dropped) == 1
    assert dropped[0].owner_kind == "WfiWordform"
    assert dropped[0].owner_guid == "wf-source"
    assert dropped[0].field_name == "SpellingStatus"
    assert "SetSpellingStatus failed" in dropped[0].reason