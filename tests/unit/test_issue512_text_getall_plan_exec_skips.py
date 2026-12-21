"""Issue #512: plan-time Texts.GetAll failures must reach exec_skips."""

from types import SimpleNamespace

from gramtrans.Lib import texts
from gramtrans.Lib.models import DroppedItemRecord, GrammarCategory, SkipReason


def _minimal_ctx():
    exec_skips = []
    return SimpleNamespace(_exec_skips=exec_skips), exec_skips


def test_getall_failure_uses_exec_skips():
    ctx, exec_skips = _minimal_ctx()

    def boom():
        raise RuntimeError("GetAll failed")

    source = SimpleNamespace(
        Texts=SimpleNamespace(GetAll=boom),
    )
    sel = SimpleNamespace(text_picks=())
    out = texts.plan_texts(sel, source, object(), ctx, {}, None)
    assert out == []
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "inventory could not be read" in sk.detail


def test_missing_texts_ops_uses_exec_skips():
    ctx, exec_skips = _minimal_ctx()
    sel = SimpleNamespace(text_picks=())
    out = texts.plan_texts(sel, SimpleNamespace(), object(), ctx, {}, None)
    assert out == []
    assert len(exec_skips) == 1
    assert "unavailable" in exec_skips[0].detail


def test_empty_inventory_no_skip():
    ctx, exec_skips = _minimal_ctx()
    source = SimpleNamespace(Texts=SimpleNamespace(GetAll=lambda: []))
    sel = SimpleNamespace(text_picks=())
    out = texts.plan_texts(sel, source, object(), ctx, {}, None)
    assert out == []
    assert exec_skips == []


def test_getall_failure_appends_dropped_collector():
    def boom():
        raise ValueError("nope")

    source = SimpleNamespace(Texts=SimpleNamespace(GetAll=boom))
    dropped: list = []
    sel = SimpleNamespace(text_picks=())
    texts.plan_texts(sel, source, object(), None, {}, dropped)
    assert len(dropped) == 1
    assert isinstance(dropped[0], DroppedItemRecord)
    assert dropped[0].field_name == "TextsOC"