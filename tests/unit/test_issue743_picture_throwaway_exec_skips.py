"""Issue #743 — throwaway dropped=[] must not hide picture losses on exec_skips."""

from types import SimpleNamespace

from gramtrans.Lib import pictures
from gramtrans.Lib.models import GrammarCategory, SkipReason


class _Sense:
    def __init__(self, guid):
        self.Guid = guid


class _Pic:
    def __init__(self, guid):
        self.Guid = guid


def test_picture_drop_sinks_to_exec_skips_when_throwaway_dropped_list():
    sense = _Sense("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee")
    pic = _Pic("11111111-2222-3333-4444-555555555555")
    throwaway: list = []
    exec_skips = []
    ctx = SimpleNamespace(
        _exec_skips=exec_skips,
        _closure_category=GrammarCategory.SENSE,
    )
    pictures._report_picture_dropped(
        throwaway, sense, pic, "missing binary at Pictures/foo.jpg", ctx)
    assert throwaway == []
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.SENSE
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "PicturesOS" in sk.detail
    assert "missing binary" in sk.detail


def test_picture_drop_prefers_context_dropped_over_throwaway_list():
    sense = _Sense("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee")
    pic = _Pic("11111111-2222-3333-4444-555555555555")
    throwaway: list = []
    run_dropped: list = []
    exec_skips = []
    ctx = SimpleNamespace(
        _dropped=run_dropped,
        _exec_skips=exec_skips,
        _closure_category=GrammarCategory.SENSE,
    )
    pictures._report_picture_dropped(
        throwaway, sense, pic, "unreadable source", ctx)
    assert throwaway == []
    assert len(run_dropped) == 1
    assert run_dropped[0].field_name == "PicturesOS"
    assert exec_skips == []