"""Issue #319: multiparagraph/custom drops must reach exec_skips with throwaway dropped=[]."""
from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import custom_values
from gramtrans.Lib.models import DroppedItemRecord, GrammarCategory, SkipReason


def test_report_custom_field_drop_throwaway_list_routes_to_exec_skips():
    exec_skips: list = []
    ctx = SimpleNamespace(
        _exec_skips=exec_skips,
        _closure_category=GrammarCategory.ENTRY,
    )
    rec = DroppedItemRecord(
        owner_kind="LexEntry",
        owner_guid="entry-guid",
        owner_label="entry",
        field_name="custom field LexEntry.Long notes",
        item_name="value",
        item_guid="",
        reason="multiparagraph value not transferred (RuntimeError: x)",
    )
    throwaway: list = []
    custom_values._report_custom_field_drop(throwaway, rec, ctx)
    assert throwaway == []
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.ENTRY
    assert sk.source_guid == "entry-guid"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "Long notes" in sk.detail


def test_report_custom_field_drop_prefers_context_dropped_over_throwaway():
    ctx_dropped: list = []
    exec_skips: list = []
    ctx = SimpleNamespace(
        _dropped=ctx_dropped,
        _exec_skips=exec_skips,
        _closure_category=GrammarCategory.ENTRY,
    )
    rec = DroppedItemRecord(
        owner_kind="LexEntry",
        owner_guid="g",
        owner_label="",
        field_name="custom field LexEntry.F",
        item_name="v",
        item_guid="",
        reason="blocked",
    )
    custom_values._report_custom_field_drop([], rec, ctx)
    assert len(ctx_dropped) == 1
    assert exec_skips == []