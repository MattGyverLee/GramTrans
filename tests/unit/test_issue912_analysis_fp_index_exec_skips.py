"""Issue #912: _analysis_fp_index GetAll failures must reach exec_skips."""

from types import SimpleNamespace

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import GrammarCategory, SkipReason


def test_get_all_failure_uses_exec_skips_when_no_fallback():
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    wordform = SimpleNamespace(guid="wf-1", Guid="wf-1")
    wa_ops = SimpleNamespace(
        GetAll=lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("GetAll refused")),
    )

    wordforms._analysis_fp_index(
        ctx, {}, wordform, wa_ops, None, None, [], dropped=None)

    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "wf-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "AnalysesOS" in sk.detail
    assert "GetAll refused" in sk.detail


def test_get_all_failure_falls_back_to_analyses_attr_without_skip():
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    existing = SimpleNamespace(guid="an-1", Guid="an-1", ApprovalStatusIcon=1)
    wordform = SimpleNamespace(guid="wf-2", Guid="wf-2", analyses=[existing])
    wa_ops = SimpleNamespace(
        GetAll=lambda *_a, **_k: (_ for _ in ()).throw(ValueError("primary read failed")),
        GetMorphBundles=lambda *_a, **_k: [],
    )

    idx = wordforms._analysis_fp_index(
        ctx, {}, wordform, wa_ops, wa_ops, None, [], dropped=None)

    assert exec_skips == []
    assert len(idx) == 1


def test_get_all_failure_records_drop_when_collector_present():
    ctx = SimpleNamespace()
    wordform = SimpleNamespace(guid="wf-3", Guid="wf-3")
    wa_ops = SimpleNamespace(
        GetAll=lambda *_a, **_k: (_ for _ in ()).throw(OSError("disk")),
    )
    dropped = []

    wordforms._analysis_fp_index(
        ctx, {}, wordform, wa_ops, None, None, [], dropped=dropped)

    assert len(dropped) == 1
    assert dropped[0].owner_kind == "WfiWordform"
    assert dropped[0].field_name == "AnalysesOS"
    assert "disk" in dropped[0].reason