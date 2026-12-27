"""Issue #788: infl reconcile drop sink with throwaway dropped=[]."""
from __future__ import annotations

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    RunContext,
    SkipReason,
)


def _ctx_exec_skips_only() -> RunContext:
    ctx = RunContext(
        source_handle=object(),
        source_project_name="S",
        source_project_path="/s",
        target_handle=object(),
        target_project_name="T",
        target_project_path="/t",
        run_id="GT-20261227-030000",
        started_at="2026-12-27T03:00:00",
    )
    exec_skips: list = []
    object.__setattr__(ctx, "_exec_skips", exec_skips)
    return ctx


def test_infl_reconcile_throwaway_drop_list_routes_to_exec_skips():
    ctx = _ctx_exec_skips_only()
    record = DroppedItemRecord(
        owner_kind="CmPossibility",
        owner_guid="pos-1",
        owner_label="POS",
        field_name="InflectableFeatsRC",
        item_name="feat-1",
        item_guid="feat-1",
        reason="deferred link not written: test",
    )
    throwaway: list = []
    assert categories._report_infl_reconcile_drop(throwaway, record, ctx) is True
    assert throwaway == []
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category is GrammarCategory.POS_INFLECTABLE_FEATS
    assert skip.source_guid == "pos-1"
    assert skip.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "feat-1" in skip.detail