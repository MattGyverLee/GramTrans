"""Issue #717: VirtualOrdering drops reach exec_skips with throwaway closure-local
``dropped=[]`` (entry/sense closure Move + Preview paths). Since #310 the
ordering queues at the closure site and the final pass emits the drop."""
from __future__ import annotations

import types
from types import SimpleNamespace

from gramtrans.Lib import virtual_ordering
from gramtrans.Lib.models import GrammarCategory, SkipReason


def test_virtual_ordering_drop_reaches_exec_skips_with_throwaway_dropped(monkeypatch):
    entry_guid = "eeeeeeee-0000-0000-0000-eeeeeeee0001"
    entry = SimpleNamespace(Guid=entry_guid, guid=entry_guid, Name="lion")
    vo_guid = "aaaaaaaa-0000-0000-0000-aaaaaaaa0001"
    ordering = SimpleNamespace(
        Guid=vo_guid,
        guid=vo_guid,
        SourceRA=entry,
        Field="Subentries",
    )
    index = {entry_guid.lower(): [ordering]}
    monkeypatch.setattr(virtual_ordering, "_virtual_order_index", lambda _ctx: index)

    throwaway: list = []
    ctx = types.SimpleNamespace(
        _exec_skips=[],
        _closure_category=GrammarCategory.AFFIXES,
    )
    virtual_ordering.queue_virtual_orderings(
        "LexEntry", entry, ctx, throwaway)
    # No ItemsRS on this fake: the final pass reports it unreadable.
    virtual_ordering.reproduce_virtual_orderings(ctx, throwaway)

    assert throwaway == []
    assert len(ctx._exec_skips) == 1
    sk = ctx._exec_skips[0]
    assert sk.category == GrammarCategory.AFFIXES
    assert sk.source_guid == entry_guid.lower()
    assert sk.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "Subentries" in sk.detail
    assert "#310" in sk.detail


def test_virtual_ordering_still_appends_explicit_local_dropped(monkeypatch):
    entry_guid = "bbbbbbbb-0000-0000-0000-bbbbbbbb0001"
    entry = SimpleNamespace(Guid=entry_guid, guid=entry_guid)
    vo = SimpleNamespace(
        Guid="cccccccc-0000-0000-0000-cccccccc0001",
        SourceRA=entry,
        Field="SensesOS",
    )
    monkeypatch.setattr(
        virtual_ordering, "_virtual_order_index", lambda _ctx: {entry_guid.lower(): [vo]})

    dropped: list = []
    # A context that cannot carry the queue falls back to an immediate
    # drop report -- never silent.
    virtual_ordering.queue_virtual_orderings(
        "LexSense", entry, object(), dropped)
    assert len(dropped) == 1
    assert dropped[0].field_name == "SensesOS"