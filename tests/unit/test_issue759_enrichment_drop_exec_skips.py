"""Issue #759 -- per-collection UPDATE enrichment drops reach exec_skips."""
from __future__ import annotations

import types

from gramtrans.Lib import transfer
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    SkipReason,
)


def test_absorb_enrichment_drops_exec_skips_when_throwaway_dropped_list():
    exec_skips: list = []
    record = DroppedItemRecord(
        owner_kind="PartOfSpeech",
        owner_guid="pos-guid",
        owner_label="Noun",
        field_name="AffixSlotsOC",
        item_name="MoInflAffixSlot",
        item_guid="slot-guid",
        reason="identity match failed: ValueError: ambiguous",
    )
    transfer._absorb_enrichment_drops([record], dropped=[], exec_skips=exec_skips)
    assert len(exec_skips) == 1
    assert exec_skips[0].category == GrammarCategory.GRAM_CATEGORIES
    assert exec_skips[0].source_guid == "pos-guid"
    assert exec_skips[0].reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "AffixSlotsOC" in exec_skips[0].detail


def test_absorb_enrichment_drops_prefers_context_dropped_collector():
    wired: list = []
    exec_skips: list = []
    ctx = types.SimpleNamespace(_dropped=wired, _exec_skips=exec_skips)
    record = DroppedItemRecord(
        owner_kind="PartOfSpeech",
        owner_guid="pos-guid",
        owner_label="",
        field_name="AffixTemplatesOS",
        item_name="MoInflAffixTemplate",
        item_guid="tmpl-guid",
        reason="not added",
    )
    transfer._absorb_enrichment_drops(
        [record], dropped=[], exec_skips=exec_skips, context=ctx)
    assert len(wired) == 1
    assert wired[0] is record
    assert exec_skips == []