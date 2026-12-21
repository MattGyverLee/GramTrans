"""Issue #404 — sense picture drops reach extra_skips when dropped is unwired."""

from types import SimpleNamespace

from gramtrans.Lib import pictures
from gramtrans.Lib.models import GrammarCategory, SkipReason


class _Sense:
    def __init__(self, guid):
        self.Guid = guid


class _Pic:
    def __init__(self, guid):
        self.Guid = guid


def test_picture_drop_sinks_to_exec_skips_when_dropped_unwired():
    sense = _Sense("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee")
    pic = _Pic("11111111-2222-3333-4444-555555555555")
    exec_skips = []
    ctx = SimpleNamespace(
        _exec_skips=exec_skips,
        _closure_category=GrammarCategory.AFFIXES,
    )
    pictures._report_picture_dropped(
        None, sense, pic, "missing binary at Pictures/foo.jpg", ctx)
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.AFFIXES
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert sk.source_guid == sense.Guid.lower()
    assert "PicturesOS" in sk.detail
    assert "missing binary" in sk.detail


def test_picture_drop_still_uses_dropped_list_when_wired():
    sense = _Sense("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee")
    pic = _Pic("11111111-2222-3333-4444-555555555555")
    dropped = []
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    pictures._report_picture_dropped(
        dropped, sense, pic, "unreadable source", ctx)
    assert len(dropped) == 1
    assert dropped[0].field_name == "PicturesOS"
    assert exec_skips == []