"""Issue #504: plan-time segment tag decide failures must reach exec_skips without dropped."""

from types import SimpleNamespace

from gramtrans.Lib import texts
from gramtrans.Lib.models import GrammarCategory, SkipReason


def test_segment_tag_decide_failure_uses_exec_skips(monkeypatch):
    poss = SimpleNamespace(guid="poss-1", Guid="poss-1", Name="Topic")
    tag = SimpleNamespace(guid="tag-1", Guid="tag-1", TagRA=poss)

    def boom(*_a, **_k):
        raise ValueError("bad tag list")

    monkeypatch.setattr(texts._references, "decide_reference", boom)

    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    decisions, guids = texts._decide_segment_tags(
        (tag,), object(), object(), {}, None, ctx=ctx)

    assert decisions == ()
    assert guids == ()
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "tag-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "could not be resolved" in sk.detail


def test_segment_tag_decide_failure_still_appends_dropped_collector(monkeypatch):
    poss = SimpleNamespace(guid="poss-2", Guid="poss-2", Name="Quote")
    tag = SimpleNamespace(guid="tag-2", Guid="tag-2", TagRA=poss)

    def boom(*_a, **_k):
        raise RuntimeError("decide blew up")

    monkeypatch.setattr(texts._references, "decide_reference", boom)

    dropped: list = []
    texts._decide_segment_tags((tag,), object(), object(), {}, dropped)

    assert len(dropped) == 1
    assert dropped[0].owner_guid == "tag-2"
    assert dropped[0].field_name == "TagRA"
    assert "decide blew up" in dropped[0].reason


def test_segment_tag_without_tagra_is_no_op():
    tag = SimpleNamespace(guid="tag-3", Guid="tag-3", TagRA=None)
    dropped: list = []
    decisions, guids = texts._decide_segment_tags(
        (tag,), object(), object(), {}, dropped)
    assert decisions == () and guids == () and dropped == []