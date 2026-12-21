"""Issue #496: genre apply UnmappedItemClassError must reach exec_skips without dropped."""

from types import SimpleNamespace

from gramtrans.Lib import texts
from gramtrans.Lib.models import DroppedItemRecord, GrammarCategory, ReferenceAction, SkipReason


def _link(src):
    return SimpleNamespace(
        action=ReferenceAction.LINK,
        source_item=src,
        target_item=src,
    )


def test_unmapped_genre_apply_uses_exec_skips(monkeypatch):
    rec = DroppedItemRecord(
        owner_kind="Text", owner_guid="t1", owner_label="",
        field_name="GenresRC", item_name="G", item_guid="g",
        reason="unmapped item class 99 for CREATE",
    )

    def boom(*_a, **_k):
        raise texts._references.UnmappedItemClassError(rec)

    monkeypatch.setattr(texts._references, "apply_reference", boom)
    monkeypatch.setattr(texts._references, "rebind_planned_link", lambda d, *a, **k: d)

    src = SimpleNamespace(guid="g", Guid="g")
    plan = SimpleNamespace(genre_decisions=(_link(src),), source_guid="t1")
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)

    texts._apply_genres(
        plan, object(), SimpleNamespace(GenresRC=[]), {}, None, None, None,
        None, ctx=ctx)

    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "t1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "unmapped item class" in sk.detail


def test_unmapped_genre_apply_still_appends_dropped_collector(monkeypatch):
    rec = DroppedItemRecord(
        owner_kind="Text", owner_guid="t1", owner_label="",
        field_name="GenresRC", item_name="G", item_guid="g",
        reason="unmapped item class",
    )

    def boom(*_a, **_k):
        raise texts._references.UnmappedItemClassError(rec)

    monkeypatch.setattr(texts._references, "apply_reference", boom)
    monkeypatch.setattr(texts._references, "rebind_planned_link", lambda d, *a, **k: d)

    src = SimpleNamespace(guid="g", Guid="g")
    plan = SimpleNamespace(genre_decisions=(_link(src),), source_guid="t1")
    dropped: list = []

    texts._apply_genres(
        plan, object(), SimpleNamespace(GenresRC=[]), {}, None, None, None,
        dropped)

    assert dropped == [rec]