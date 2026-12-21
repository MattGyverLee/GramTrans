"""Issue #398: structural-rebuild GUID-collision refusal must reach RunReport."""
from __future__ import annotations

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    PlannedOverwrite,
    SkipReason,
)


def test_guid_collision_blocked_emits_drop_when_collector_wired():
    dropped: list = []
    problems = ["GUID abc (PhSequenceContext) cannot be reused"]

    result = categories._report_guid_collision_blocked(
        dropped, "rule-guid-0001", problems)

    assert result is None
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.owner_guid == "rule-guid-0001"
    assert rec.field_name == "StrucDescOS/RightHandSidesOS"
    assert "issue #47" in rec.reason


def test_guid_collision_blocked_returns_skip_without_collector():
    problems = ["GUID abc (PhSequenceContext) cannot be reused"]

    skip = categories._report_guid_collision_blocked(
        None, "rule-guid-0002", problems)

    assert skip is not None
    assert skip.category == GrammarCategory.PHONOLOGICAL_RULES
    assert skip.source_guid == "rule-guid-0002"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "structural_rebuild refused" in skip.detail
    assert "issue #47" in skip.detail


def test_guid_collision_blocked_honours_overwrite_category():
    ow = PlannedOverwrite(
        category=GrammarCategory.PHONOLOGICAL_RULES,
        source_guid="rule-guid-0003",
        target_guid="rule-guid-0003",
        summary="rule",
        write_mode="structural_rebuild",
    )
    skip = categories._report_guid_collision_blocked(
        None, ow.source_guid, ["collision"], category=ow.category)
    assert skip.category == GrammarCategory.PHONOLOGICAL_RULES


def test_guid_collision_blocked_tolerates_no_sink_and_no_category():
    """Direct callers with no collector and no category must not crash."""
    categories._report_guid_collision_blocked(None, "x", ["p"])