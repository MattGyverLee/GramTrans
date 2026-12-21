"""Issue #494: planned LINK rebind failures must not vanish without a drop collector."""

from types import SimpleNamespace

from gramtrans.Lib import texts
from gramtrans.Lib.models import GrammarCategory, ReferenceAction, SkipReason


def test_rebind_or_drop_none_uses_exec_skips(monkeypatch):
    """_rebind_or_drop lands on ctx._exec_skips when rebind_planned_link returns None."""

    decision = SimpleNamespace(source_item=object(), action=ReferenceAction.LINK)
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    monkeypatch.setattr(texts._references, "rebind_planned_link", lambda *a, **k: None)

    out = texts._rebind_or_drop(
        decision, object(), object(), {}, object(), None,
        "TextTag", "tag-owner-guid", "Tag", ctx=ctx)

    assert out is None
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "tag-owner-guid"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "rebound" in sk.detail


def test_rebind_or_drop_exception_uses_exec_skips(monkeypatch):
    """Rebind exceptions follow the same exec_skips sink as a None rebound."""

    decision = SimpleNamespace(source_item=None, action=ReferenceAction.LINK)
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)

    def _boom(*_a, **_k):
        raise RuntimeError("cache stale")

    monkeypatch.setattr(texts._references, "rebind_planned_link", _boom)

    out = texts._rebind_or_drop(
        decision, object(), object(), {}, object(), None,
        "Text", "text-guid", "Genres", ctx=ctx)

    assert out is None
    assert len(exec_skips) == 1
    assert "Text.Genres" in exec_skips[0].detail