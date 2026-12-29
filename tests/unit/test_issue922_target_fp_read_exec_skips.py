"""Issue #922: _target_analysis_fingerprint morph/gloss read failures reach sinks."""

from types import SimpleNamespace

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import GrammarCategory, SkipReason


def test_get_morph_bundles_failure_during_fingerprint_uses_exec_skips():
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    analysis = SimpleNamespace(guid="an-1", Guid="an-1", ApprovalStatusIcon=1)
    wordform = SimpleNamespace(guid="wf-1", Guid="wf-1")
    wa_ops = SimpleNamespace(
        GetAll=lambda *_a, **_k: [analysis],
        GetMorphBundles=lambda *_a, **_k: (_ for _ in ()).throw(
            RuntimeError("GetMorphBundles refused")),
    )

    wordforms._analysis_fp_index(
        ctx, {}, wordform, wa_ops, None, None, [], dropped=None)

    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "an-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "MorphBundlesOS" in sk.detail
    assert "GetMorphBundles refused" in sk.detail


def test_get_glosses_failure_during_fingerprint_records_drop():
    ctx = SimpleNamespace()
    analysis = SimpleNamespace(guid="an-2", Guid="an-2", ApprovalStatusIcon=1)
    wordform = SimpleNamespace(guid="wf-2", Guid="wf-2")
    wa_ops = SimpleNamespace(
        GetAll=lambda *_a, **_k: [analysis],
        GetMorphBundles=lambda *_a, **_k: [],
        GetGlosses=lambda *_a, **_k: (_ for _ in ()).throw(
            OSError("gloss read failed")),
    )
    dropped = []

    wordforms._analysis_fp_index(
        ctx, {}, wordform, wa_ops, wa_ops, None, [], dropped=dropped)

    assert len(dropped) == 1
    assert dropped[0].owner_kind == "WfiAnalysis"
    assert dropped[0].field_name == "Glosses"
    assert "gloss read failed" in dropped[0].reason