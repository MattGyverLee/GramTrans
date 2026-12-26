"""Issue #761: Move OVERWRITE must sink losses to exec_skips with throwaway dropped=[]."""
from __future__ import annotations

import logging

from gramtrans.Lib import transfer
from gramtrans.Lib.models import GrammarCategory, PlannedOverwrite, Skip, SkipReason
from tests.unit.test_overwrite_blanking import (
    TAG,
    _FakeEntry,
    _FakeLexEntryOps,
    _FakeProject,
    _FakeReportSink,
    _FakeSense,
    _FakeSensesOps,
    patch_lcmodel,
)


def test_overwrite_sense_sense_type_fallback_exec_skips_throwaway_dropped(
        patch_lcmodel, caplog,
):
    entry_guid = "66666666-0000-0000-0000-000000000006"
    sense_guid = "77777777-0000-0000-0000-000000000007"
    custom_sense_type_guid = "custom-sense-type-guid-absent-from-target"

    tgt_sense = _FakeSense(sense_guid, syncable_props={"Gloss": {}})
    tgt_entry = _FakeEntry(entry_guid, syncable_props={}, senses=[tgt_sense])
    src_sense = _FakeSense(
        sense_guid,
        syncable_props={"Gloss": {}, "SenseTypeRA": custom_sense_type_guid,
                         "DoNotPublishInRC": frozenset(),
                         "DoNotShowMainEntryInRC": frozenset()},
    )
    src_entry = _FakeEntry(entry_guid, syncable_props={}, senses=[src_sense])
    senses_ops = _FakeSensesOps(sense_type_by_guid={})
    target = _FakeProject(_FakeLexEntryOps([tgt_entry]), senses_ops)
    source = _FakeProject(_FakeLexEntryOps([src_entry]), senses_ops)
    overwrite = PlannedOverwrite(
        category=GrammarCategory.SENSE,
        source_guid=sense_guid,
        target_guid=sense_guid,
        summary="overwrite sense",
        owner_guid=entry_guid,
    )
    exec_skips: list[Skip] = []
    ctx = type("Ctx", (), {"_exec_skips": exec_skips})()

    with caplog.at_level(logging.WARNING):
        transfer._execute_overwrite(
            overwrite, source, target, _FakeReportSink(), TAG,
            dropped=[], context=ctx,
        )

    assert len(exec_skips) == 1
    assert exec_skips[0].reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "SenseTypeRA" in exec_skips[0].detail