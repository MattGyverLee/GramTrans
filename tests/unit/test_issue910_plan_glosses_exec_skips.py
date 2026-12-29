"""Issue #910: plan_glosses GetAll failures must reach exec_skips."""

from types import SimpleNamespace

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import GrammarCategory, SkipReason


def _human_eval_approved(source, analysis, dropped=None, ctx=None):  # noqa: ARG001
    return SimpleNamespace(approved=True)


def test_get_all_failure_uses_exec_skips_when_no_fallback(monkeypatch):
    monkeypatch.setattr(wordforms, "_gloss_human_evaluation", _human_eval_approved)
    exec_skips = []
    source = SimpleNamespace(
        WfiGlosses=SimpleNamespace(
            GetAll=lambda *_a, **_k: (_ for _ in ()).throw(
                RuntimeError("GetAll refused")),
        ),
    )
    ctx = SimpleNamespace(_exec_skips=exec_skips, source_handle=source)
    analysis = SimpleNamespace(guid="an-1", Guid="an-1")

    out = wordforms.plan_glosses(analysis, source, object(), ctx, None)

    assert out == []
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "an-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "Glosses" in sk.detail
    assert "GetAll refused" in sk.detail


def test_get_all_failure_falls_back_to_glosses_attr_without_skip(monkeypatch):
    monkeypatch.setattr(wordforms, "_gloss_human_evaluation", _human_eval_approved)
    exec_skips = []
    gloss = SimpleNamespace(guid="gl-1", Guid="gl-1", ApprovalStatusIcon=1)
    analysis = SimpleNamespace(guid="an-2", Guid="an-2", glosses=[gloss])
    source = SimpleNamespace(
        WfiGlosses=SimpleNamespace(
            GetForm=lambda *_a, **_k: "gloss text",
            GetAll=lambda *_a, **_k: (_ for _ in ()).throw(
                ValueError("primary read failed")),
        ),
    )
    ctx = SimpleNamespace(_exec_skips=exec_skips, source_handle=source)

    out = wordforms.plan_glosses(analysis, source, object(), ctx, None)

    assert len(out) == 1
    assert out[0].source_guid == "gl-1"
    assert exec_skips == []


def test_get_all_failure_reports_to_dropped_list_when_wired(monkeypatch):
    monkeypatch.setattr(wordforms, "_gloss_human_evaluation", _human_eval_approved)
    dropped = []
    source = SimpleNamespace(
        WfiGlosses=SimpleNamespace(
            GetAll=lambda *_a, **_k: (_ for _ in ()).throw(OSError("disk")),
        ),
    )
    ctx = SimpleNamespace(source_handle=source)
    analysis = SimpleNamespace(guid="an-3", Guid="an-3")

    out = wordforms.plan_glosses(analysis, source, object(), ctx, dropped)

    assert out == []
    assert len(dropped) == 1
    assert dropped[0].owner_guid == "an-3"
    assert dropped[0].field_name == "Glosses"
    assert "disk" in dropped[0].reason