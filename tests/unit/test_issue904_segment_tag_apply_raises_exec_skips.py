"""Issue #904: tag apply_reference exceptions must reach dropped / exec_skips."""

from types import SimpleNamespace

from gramtrans.Lib import texts
from gramtrans.Lib.models import GrammarCategory, ReferenceAction, SkipReason


def _link(src, *, target_item=None):
    return SimpleNamespace(
        action=ReferenceAction.LINK,
        source_item=src,
        target_item=target_item,
    )


def test_tag_apply_raises_uses_exec_skips_not_stale_target_item(monkeypatch):
    """Raises must report; must not fall back to Preview target_item (#904)."""
    src = SimpleNamespace(guid="tag-src", Guid="tag-src")
    stale = SimpleNamespace(guid="stale-target", Guid="stale-target")
    seg_plan = SimpleNamespace(
        source_guid="seg-1",
        tag_decisions=(_link(src, target_item=stale),),
        tag_source_guids=("tag-guid",),
    )
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    created = []

    monkeypatch.setattr(texts._references, "rebind_planned_link", lambda d, *a, **k: d)

    def _boom(*_a, **_k):
        raise RuntimeError("apply refused")

    monkeypatch.setattr(texts._references, "apply_reference", _boom)
    monkeypatch.setattr(
        texts, "_create_text_tag",
        lambda *a, **k: created.append(1) or object(),
    )

    texts._apply_segment_tags(
        seg_plan, object(), object(), object(), {}, None, None, None,
        dropped=None, ctx=ctx)

    assert not created
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "seg-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "apply failed" in sk.detail
    assert "apply refused" in sk.detail


def test_tag_apply_raises_still_appends_dropped_collector(monkeypatch):
    src = SimpleNamespace(guid="tag-src", Guid="tag-src")
    seg_plan = SimpleNamespace(
        source_guid="seg-1",
        tag_decisions=(_link(src),),
        tag_source_guids=(),
    )
    dropped: list = []

    monkeypatch.setattr(texts._references, "rebind_planned_link", lambda d, *a, **k: d)
    def _boom(*_a, **_k):
        raise RuntimeError("nope")

    monkeypatch.setattr(texts._references, "apply_reference", _boom)

    texts._apply_segment_tags(
        seg_plan, object(), object(), object(), {}, None, None, None,
        dropped=dropped, ctx=None)

    assert len(dropped) == 1
    assert dropped[0].owner_kind == "Segment"
    assert "apply failed" in dropped[0].reason
    assert "nope" in dropped[0].reason