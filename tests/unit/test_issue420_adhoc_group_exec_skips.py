"""Issue #420: adhoc group re-parent drops reach exec_skips when dropped is None."""
from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    SkipReason,
)


def test_group_reparent_failure_reaches_exec_skips_when_dropped_none():
    ctx = SimpleNamespace(_exec_skips=[])
    categories._report_adhoc_drop(
        None,
        DroppedItemRecord(
            owner_kind="MoAdhocProhibGr",
            owner_guid="group-guid-1",
            owner_label="",
            field_name="MembersOC",
            item_name="child-guid-a",
            item_guid="child-guid-a",
            reason=(
                "ad-hoc prohibition could not be re-parented into its group "
                "(RuntimeError) -- the rule exists in the target but hangs off "
                "MoMorphData instead of its group, which no class count can show"
            ),
        ),
        ctx=ctx,
    )
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category == GrammarCategory.ADHOC_COMPOUND_RULES
    assert skip.source_guid == "group-guid-1"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "MembersOC" in skip.detail
    assert "child-guid-a" in skip.detail


def test_group_reparent_failure_still_uses_dropped_list():
    dropped = []
    categories._report_adhoc_drop(
        dropped,
        DroppedItemRecord(
            owner_kind="MoAdhocProhibGr",
            owner_guid="group-guid-2",
            owner_label="",
            field_name="MembersOC",
            item_name="child-guid-b",
            item_guid="child-guid-b",
            reason="re-parent failed",
        ),
    )
    assert len(dropped) == 1
    assert isinstance(dropped[0], DroppedItemRecord)
    assert dropped[0].item_guid == "child-guid-b"