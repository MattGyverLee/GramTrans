"""Issue #741: phon-rule reporters prefer exec_skips over throwaway dropped=[]."""
from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    SkipReason,
)


def test_phon_rule_flat_drop_throwaway_list_routes_to_exec_skips():
    dropped: list = []
    exec_skips: list = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)

    categories._report_phon_rule_flat_drop(
        dropped,
        class_name="PhRegularRule",
        rule_guid="RULE-GUID-1",
        field_name="SyncableProperties",
        item_name="RULE-GUID-1",
        reason="PhonRules sync failed: RuntimeError: boom",
        ctx=ctx,
    )

    assert dropped == []
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.PHONOLOGICAL_RULES
    assert skip.source_guid == "rule-guid-1"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "SyncableProperties" in skip.detail
    assert "boom" in skip.detail


def test_phon_rule_flat_drop_prefers_context_dropped_over_throwaway():
    wired: list = []
    thrown: list = []
    exec_skips: list = []
    ctx = SimpleNamespace(_dropped=wired, _exec_skips=exec_skips)

    categories._report_phon_rule_flat_drop(
        thrown,
        class_name="PhSegmentRule",
        rule_guid="abc",
        field_name="SyncableProperties",
        item_name="abc",
        reason="test",
        ctx=ctx,
    )

    assert len(wired) == 1
    assert isinstance(wired[0], DroppedItemRecord)
    assert thrown == []
    assert exec_skips == []