"""Issue #400: unfilled POS owned collections must reach exec_skips without dropped."""
from __future__ import annotations

from gramtrans.Lib import transfer
from gramtrans.Lib.models import (
    DroppedItemRecord,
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


def test_unfilled_pos_collections_record_drops_when_collector_wired():
    dropped: list = []
    transfer._record_unfilled_pos_collections(
        _pos_action(), dropped, "owned-collection fill raised RuntimeError: boom")
    assert len(dropped) == 7
    assert all(isinstance(r, DroppedItemRecord) for r in dropped)
    assert {r.field_name for r in dropped} == {
        "AffixSlotsOC",
        "AffixTemplatesOS",
        "InflectableFeatsRC",
        "SubPossibilitiesOS",
        "StemNamesOC",
        "InflectionClassesOC",
        "ReferenceFormsOC",
    }
    assert all("RuntimeError" in r.reason for r in dropped)


def test_unfilled_pos_collections_append_skips_when_collector_unwired():
    exec_skips: list = []
    transfer._record_unfilled_pos_collections(
        _pos_action(), None, "source POS not found",
        exec_skips=exec_skips)
    assert len(exec_skips) == 7
    assert all(isinstance(s, Skip) for s in exec_skips)
    assert all(s.category == GrammarCategory.GRAM_CATEGORIES for s in exec_skips)
    assert all(s.source_guid == "pos-guid-1" for s in exec_skips)
    assert all(s.reason == SkipReason.DEPENDENCY_UNRESOLVED for s in exec_skips)
    details = " | ".join(s.detail for s in exec_skips)
    assert "AffixSlotsOC" in details
    assert "ReferenceFormsOC" in details


def test_unfilled_pos_collections_no_collector_no_exec_skips_is_noop():
    transfer._record_unfilled_pos_collections(
        _pos_action(), None, "fill failed", exec_skips=None)