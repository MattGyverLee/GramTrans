"""Issue #782 -- unfilled POS collections must reach exec_skips with throwaway dropped=[]."""
from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import transfer
from gramtrans.Lib.models import (
    GrammarCategory,
    PlannedAction,
    Skip,
    SkipReason,
)


def _pos_action():
    return PlannedAction(
        category=GrammarCategory.GRAM_CATEGORIES,
        source_guid="pos-guid-1",
        intended_target_guid="pos-guid-1",
        summary="Verb",
    )


def test_unfilled_pos_throwaway_dropped_list_routes_to_exec_skips():
    throwaway: list = []
    exec_skips: list = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    transfer._record_unfilled_pos_collections(
        _pos_action(),
        throwaway,
        "owned-collection fill raised RuntimeError: boom",
        exec_skips=exec_skips,
        context=ctx,
    )
    assert throwaway == []
    assert len(exec_skips) == 7
    assert all(isinstance(s, Skip) for s in exec_skips)
    assert all(s.reason == SkipReason.DEPENDENCY_UNRESOLVED for s in exec_skips)
    assert "AffixSlotsOC" in exec_skips[0].detail


def test_unfilled_pos_prefers_context_dropped_over_throwaway():
    wired: list = []
    throwaway: list = []
    exec_skips: list = []
    ctx = SimpleNamespace(_dropped=wired, _exec_skips=exec_skips)
    transfer._record_unfilled_pos_collections(
        _pos_action(),
        throwaway,
        "fill failed",
        exec_skips=exec_skips,
        context=ctx,
    )
    assert len(wired) == 7
    assert throwaway == []
    assert exec_skips == []