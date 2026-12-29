"""Issue #927: _target_verdict ApprovalStatusIcon read failures reach sinks."""

from types import SimpleNamespace

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import GrammarCategory, SkipReason


class _AnalysisIconReadFails:
    guid = "an-1"
    Guid = "an-1"

    @property
    def ApprovalStatusIcon(self):
        raise RuntimeError("ApprovalStatusIcon refused")


def test_verdict_read_failure_during_fingerprint_uses_exec_skips():
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    analysis = _AnalysisIconReadFails()
    wordform = SimpleNamespace(guid="wf-1", Guid="wf-1")
    wa_ops = SimpleNamespace(
        GetAll=lambda *_a, **_k: [analysis],
        GetMorphBundles=lambda *_a, **_k: [],
    )

    wordforms._analysis_fp_index(
        ctx, {}, wordform, wa_ops, None, None, [], dropped=None)

    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "an-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "HumanEvaluation" in sk.detail
    assert "ApprovalStatusIcon refused" in sk.detail


def test_verdict_read_failure_records_drop_when_collector_present():
    ctx = SimpleNamespace()
    analysis = _AnalysisIconReadFails()
    analysis.guid = "an-2"
    analysis.Guid = "an-2"
    wordform = SimpleNamespace(guid="wf-2", Guid="wf-2")
    wa_ops = SimpleNamespace(
        GetAll=lambda *_a, **_k: [analysis],
        GetMorphBundles=lambda *_a, **_k: [],
    )
    dropped = []

    wordforms._analysis_fp_index(
        ctx, {}, wordform, wa_ops, None, None, [], dropped=dropped)

    assert len(dropped) == 1
    assert dropped[0].owner_kind == "WfiAnalysis"
    assert dropped[0].field_name == "HumanEvaluation"
    assert "ApprovalStatusIcon refused" in dropped[0].reason