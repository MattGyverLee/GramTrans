"""Issue #735: throwaway dropped=[] must not hide exec_skips on closure paths."""
from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import custom_values
from gramtrans.Lib.models import DroppedItemRecord, GrammarCategory, SkipReason
from gramtrans.Lib.scalar_fields import _report_scalar_drop


class _CatsStub:
    def __init__(self):
        self.appended: list = []

    def _append_dropped_once(self, dropped, record):
        self.appended.append((dropped, record))


def test_report_scalar_drop_throwaway_list_routes_to_exec_skips():
    c = _CatsStub()
    exec_skips: list = []
    ctx = SimpleNamespace(
        _exec_skips=exec_skips,
        _closure_category=GrammarCategory.ENTRY,
    )
    rec = DroppedItemRecord(
        owner_kind="LexSense",
        owner_guid="guid-1",
        owner_label="sense",
        field_name="AnthroNote",
        item_name="AnthroNote",
        item_guid="",
        reason="ws unmapped",
    )
    _report_scalar_drop(c, [], rec, ctx)
    assert not c.appended
    assert len(exec_skips) == 1
    assert exec_skips[0].source_guid == "guid-1"
    assert "AnthroNote" in exec_skips[0].detail


def test_report_custom_field_drop_throwaway_list_routes_to_exec_skips():
    exec_skips: list = []
    ctx = SimpleNamespace(
        _exec_skips=exec_skips,
        _closure_category=GrammarCategory.SENSE,
    )
    rec = DroppedItemRecord(
        owner_kind="LexSense",
        owner_guid="GUID-2",
        owner_label="sense",
        field_name="custom field LexSense.X",
        item_name="v",
        item_guid="",
        reason="blocked",
    )
    custom_values._report_custom_field_drop([], rec, ctx)
    assert len(exec_skips) == 1
    assert exec_skips[0].category is GrammarCategory.SENSE
    assert exec_skips[0].source_guid == "guid-2"
    assert exec_skips[0].reason is SkipReason.DEPENDENCY_UNRESOLVED