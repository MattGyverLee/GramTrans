"""Issue #498: tag apply_reference failures must reach exec_skips without dropped."""

from types import SimpleNamespace

from gramtrans.Lib import texts
from gramtrans.Lib.models import GrammarCategory, ReferenceAction, SkipReason


def _link(src):
    return SimpleNamespace(
        action=ReferenceAction.LINK,
        source_item=src,
        target_item=None,
    )


def test_tag_apply_none_uses_exec_skips(monkeypatch):
    """When apply_reference returns None, Move must not skip silently."""

    src = SimpleNamespace(guid="tag-src", Guid="tag-src")
    seg_plan = SimpleNamespace(
        source_guid="seg-1",
        tag_decisions=(_link(src),),
        tag_source_guids=("tag-guid",),
    )
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)

    monkeypatch.setattr(texts._references, "rebind_planned_link", lambda d, *a, **k: d)
    monkeypatch.setattr(texts._references, "apply_reference", lambda *a, **k: None)

    texts._apply_segment_tags(
        seg_plan, object(), object(), object(), {}, None, None, None,
        dropped=None, ctx=ctx)

    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "seg-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "Tag" in sk.detail or "tag" in sk.detail.lower()


def test_tag_apply_none_still_appends_dropped_collector(monkeypatch):
    src = SimpleNamespace(guid="tag-src", Guid="tag-src")
    seg_plan = SimpleNamespace(
        source_guid="seg-1",
        tag_decisions=(_link(src),),
        tag_source_guids=(),
    )
    dropped: list = []

    monkeypatch.setattr(texts._references, "rebind_planned_link", lambda d, *a, **k: d)
    monkeypatch.setattr(texts._references, "apply_reference", lambda *a, **k: None)

    texts._apply_segment_tags(
        seg_plan, object(), object(), object(), {}, None, None, None,
        dropped=dropped, ctx=None)

    assert len(dropped) == 1
    assert dropped[0].owner_kind == "Segment"
    assert "text-markup tag" in dropped[0].reason