"""Issue #917: GetHumanEvaluation read failures must reach exec_skips."""

from types import SimpleNamespace

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import GrammarCategory, SkipReason


def test_analysis_ops_get_human_evaluation_failure_uses_exec_skips():
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    analysis = SimpleNamespace(guid="an-1", Guid="an-1", ApprovalStatusIcon=1)
    source = SimpleNamespace(
        WfiAnalyses=SimpleNamespace(
            GetHumanEvaluation=lambda *_a, **_k: (_ for _ in ()).throw(
                RuntimeError("GetHumanEvaluation refused")),
        ),
    )

    ev = wordforms._human_evaluation(source, analysis, dropped=None, ctx=ctx)

    assert ev is None
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "an-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "HumanEvaluation" in sk.detail
    assert "GetHumanEvaluation refused" in sk.detail


def test_analysis_ops_get_human_evaluation_failure_records_drop():
    ctx = SimpleNamespace()
    analysis = SimpleNamespace(guid="an-2", Guid="an-2")
    source = SimpleNamespace(
        WfiAnalyses=SimpleNamespace(
            GetHumanEvaluation=lambda *_a, **_k: (_ for _ in ()).throw(
                OSError("disk")),
        ),
    )
    dropped = []

    wordforms._human_evaluation(source, analysis, dropped=dropped, ctx=ctx)

    assert len(dropped) == 1
    assert dropped[0].owner_kind == "WfiAnalysis"
    assert dropped[0].field_name == "HumanEvaluation"
    assert "disk" in dropped[0].reason


def test_gloss_ops_get_human_evaluation_failure_uses_exec_skips():
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    gloss = SimpleNamespace(guid="gl-1", Guid="gl-1", ApprovalStatusIcon=1)
    source = SimpleNamespace(
        WfiGlosses=SimpleNamespace(
            GetHumanEvaluation=lambda *_a, **_k: (_ for _ in ()).throw(
                ValueError("gloss eval read failed")),
        ),
    )

    ev = wordforms._gloss_human_evaluation(source, gloss, dropped=None, ctx=ctx)

    assert ev is None
    assert len(exec_skips) == 1
    assert exec_skips[0].source_guid == "gl-1"
    assert "HumanEvaluation" in exec_skips[0].detail


def test_live_icon_path_unchanged_when_ops_hook_absent():
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    analysis = SimpleNamespace(guid="an-3", Guid="an-3", ApprovalStatusIcon=1)
    source = SimpleNamespace(WfiAnalyses=SimpleNamespace())

    ev = wordforms._human_evaluation(source, analysis, dropped=None, ctx=ctx)

    assert ev is not None
    assert ev.Approves is True
    assert exec_skips == []