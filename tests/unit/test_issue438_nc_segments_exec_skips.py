"""Issue #438: PhNCSegments drops reach exec_skips when drop collector unwired."""
from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import categories
from gramtrans.Lib.models import DroppedItemRecord, GrammarCategory, SkipReason


class _AddList(list):
    def Add(self, item):  # noqa: N802 -- mirrors LCM
        self.append(item)


class _RaisingSegmentsRC:
    def __init__(self, items=()):
        self._items = list(items)

    def Add(self, member):
        raise TypeError("No method matches given arguments")

    def __iter__(self):
        return iter(self._items)


class _NoopSegmentsRC:
    def __init__(self, items=()):
        self._items = list(items)

    def Add(self, member):  # noqa: N802
        return None

    def __iter__(self):
        return iter(self._items)


class _Phoneme:
    def __init__(self, guid):
        self.Guid = guid


def test_add_failure_routes_to_exec_skips_when_dropped_unwired():
    segs = _RaisingSegmentsRC()
    phon = _Phoneme("phon-1")
    ctx = SimpleNamespace(_exec_skips=[])
    ok = categories._try_add_nc_segments_rc_member(
        segs, phon, owner_guid="nc-1", dropped=None, context=ctx)
    assert ok is False
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category is GrammarCategory.NATURAL_CLASSES
    assert skip.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "SegmentsRC" in skip.detail and "SegmentsRC.Add failed" in skip.detail


def test_unresolved_member_routes_to_exec_skips():
    dropped = None
    ctx = SimpleNamespace(_exec_skips=[])
    categories._report_nc_segments_drop(
        dropped,
        DroppedItemRecord(
            owner_kind="PhNCSegments",
            owner_guid="nc-9",
            owner_label="guid=nc-9",
            field_name="SegmentsRC",
            item_name="guid=phon-miss",
            item_guid="phon-miss",
            reason="no counterpart phoneme",
        ),
        ctx,
    )
    assert len(ctx._exec_skips) == 1
    assert ctx._exec_skips[0].source_guid == "nc-9"


def test_explicit_dropped_still_used_for_unit_harness():
    segs = _RaisingSegmentsRC()
    phon = _Phoneme("phon-2")
    dropped = []
    ok = categories._try_add_nc_segments_rc_member(
        segs, phon, owner_guid="nc-2", dropped=dropped, context=None)
    assert ok is False
    assert len(dropped) == 1


def test_silent_noop_routes_to_exec_skips_when_dropped_unwired():
    segs = _NoopSegmentsRC()
    phon = _Phoneme("phon-3")
    ctx = SimpleNamespace(_exec_skips=[])
    ok = categories._try_add_nc_segments_rc_member(
        segs, phon, owner_guid="nc-3", dropped=None, context=ctx)
    assert ok is False
    assert len(ctx._exec_skips) == 1
    assert "WRITE_FAILED" in ctx._exec_skips[0].detail
    assert "read-back" in ctx._exec_skips[0].detail