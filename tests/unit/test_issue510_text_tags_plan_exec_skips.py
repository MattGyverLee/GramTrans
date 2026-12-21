"""Issue #510: plan-time text-markup tag read failures must reach exec_skips."""

from types import SimpleNamespace

from gramtrans.Lib import texts
from gramtrans.Lib.models import DroppedItemRecord, GrammarCategory, SkipReason


def _minimal_ctx():
    exec_skips = []
    return SimpleNamespace(_exec_skips=exec_skips), exec_skips


class _BadTags:
    def __iter__(self):
        raise RuntimeError("bad tags")


def test_duck_tags_read_failure_uses_exec_skips():
    ctx, exec_skips = _minimal_ctx()
    text = SimpleNamespace(tags=_BadTags())

    out = texts._source_text_tags(
        object(), text, dropped=None, ctx=ctx,
        text_guid="txt-1", text_label="Story",
    )
    assert out == []
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "txt-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "tags could not be read" in sk.detail


def test_tags_oc_read_failure_uses_exec_skips():
    ctx, exec_skips = _minimal_ctx()

    def boom(_t):
        raise ValueError("GetContents failed")

    source = SimpleNamespace(
        Texts=SimpleNamespace(GetContents=boom),
    )
    out = texts._source_text_tags(
        source, SimpleNamespace(), dropped=None, ctx=ctx,
        text_guid="txt-2", text_label="T",
    )
    assert out == []
    assert len(exec_skips) == 1
    assert "contents could not be read" in exec_skips[0].detail


class _BadTagsOc:
    def __iter__(self):
        raise OSError("TagsOC list gone")


def test_tags_oc_enumeration_failure_uses_exec_skips():
    ctx, exec_skips = _minimal_ctx()
    contents = SimpleNamespace(TagsOC=_BadTagsOc())
    source = SimpleNamespace(
        Texts=SimpleNamespace(GetContents=lambda _t: contents),
    )
    out = texts._source_text_tags(
        source, SimpleNamespace(), dropped=None, ctx=ctx,
        text_guid="txt-3", text_label="Cap",
    )
    assert out == []
    assert len(exec_skips) == 1
    assert "tag collection could not be read" in exec_skips[0].detail


def test_empty_tags_no_skip():
    ctx, exec_skips = _minimal_ctx()
    source = SimpleNamespace(
        Texts=SimpleNamespace(GetContents=lambda _t: SimpleNamespace(TagsOC=[])),
    )
    out = texts._source_text_tags(
        source, SimpleNamespace(), dropped=None, ctx=ctx,
        text_guid="txt-4", text_label="",
    )
    assert out == []
    assert exec_skips == []


def test_tag_read_failure_appends_dropped_collector():
    text = SimpleNamespace(tags=object())  # not iterable -> TypeError on list()
    dropped: list = []
    texts._source_text_tags(
        object(), text, dropped=dropped, ctx=None,
        text_guid="txt-5", text_label="X",
    )
    assert len(dropped) == 1
    assert isinstance(dropped[0], DroppedItemRecord)
    assert dropped[0].field_name == "TagsOC"