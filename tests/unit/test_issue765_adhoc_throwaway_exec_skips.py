"""Issue #765: _report_adhoc_drop prefers exec_skips over throwaway dropped=[]."""
from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    SkipReason,
)


def _record() -> DroppedItemRecord:
    return DroppedItemRecord(
        owner_kind="MoAlloAdhocProhib",
        owner_guid="rule-guid",
        owner_label="",
        field_name="FirstAllomorphRA",
        item_name="mem-1",
        item_guid="mem-1",
        reason="test loss",
    )


def test_report_adhoc_drop_reaches_exec_skips_with_throwaway_dropped():
    ctx = SimpleNamespace(_exec_skips=[])
    categories._report_adhoc_drop([], _record(), ctx=ctx)
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category == GrammarCategory.ADHOC_COMPOUND_RULES
    assert skip.source_guid == "rule-guid"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "FirstAllomorphRA" in skip.detail


def test_report_adhoc_drop_prefers_context_dropped_over_throwaway():
    ctx_dropped: list[DroppedItemRecord] = []
    ctx = SimpleNamespace(_dropped=ctx_dropped, _exec_skips=[])
    local: list[DroppedItemRecord] = []
    categories._report_adhoc_drop(local, _record(), ctx=ctx)
    assert len(ctx_dropped) == 1
    assert local == []