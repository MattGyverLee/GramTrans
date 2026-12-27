"""Issue #731: Preview plan-owned drops reach exec_skips with throwaway dropped=[]."""
from __future__ import annotations

import test_owned_object_walk as w

from gramtrans.Lib import owned
from gramtrans.Lib.models import DroppedItemRecord, RunContext, SkipReason


def _ctx_exec_skips_only() -> RunContext:
    ctx = RunContext(
        source_handle=object(),
        source_project_name="SrcProj",
        source_project_path="/src",
        target_handle=object(),
        target_project_name="TgtProj",
        target_project_path="/tgt",
        run_id="GT-20261225-215000",
        started_at="2026-12-25T21:50:00",
    )
    object.__setattr__(ctx, "_exec_skips", [])
    return ctx


def test_report_owned_plan_drop_throwaway_list_routes_to_exec_skips():
    ctx = _ctx_exec_skips_only()
    owned._report_owned_plan_drop(
        [],
        DroppedItemRecord(
            owner_kind="LexSense",
            owner_guid="sense-1",
            owner_label="sense",
            field_name="SensesOS",
            item_name="child",
            item_guid="child-1",
            reason="cyclic owned-object reference",
        ),
        ctx,
    )
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "cyclic owned-object reference" in skip.detail
    assert skip.source_guid == "sense-1"


def _cyclic_sense_tree():
    loop = w._FakeSourceSense("cycle", gloss="loop")
    loop.SensesOS = [loop]
    return w._FakeSourceSense("top", gloss="top", sub_senses=(loop,))


def test_plan_owned_cyclic_throwaway_dropped_routes_to_exec_skips():
    ctx = w._FakeContext(w._FakeProject(), w._FakeProject())
    object.__setattr__(ctx, "_exec_skips", [])
    owned.plan_owned_object_decisions(_cyclic_sense_tree(), ctx, {}, [])
    assert len(ctx._exec_skips) == 1
    assert "cyclic owned-object reference" in ctx._exec_skips[0].detail