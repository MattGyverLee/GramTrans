"""Issue #597: slots_execute_action Carrier B reaches exec_skips."""
from __future__ import annotations

import sys
import types
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    PlannedAction,
    RunContext,
    SkipReason,
    WSMapping,
)


class _FakeSlot:
    def __init__(self, guid: str) -> None:
        self.guid = guid.lower()
        self.Optional = False


class _FakePos:
    def __init__(self, pos_guid: str, slot: _FakeSlot) -> None:
        self.guid = pos_guid.lower()
        self.AffixSlotsOC = [slot]


def _run_carrier_failure(monkeypatch, *, dropped, exec_skips, slot_guid: str,
                         carrier_side_effect):
    src_slot = _FakeSlot(slot_guid)
    pos_guid = "owner-pos-597"
    src_pos = _FakePos(pos_guid, src_slot)
    target_pos = SimpleNamespace(AffixSlotsOC=SimpleNamespace(Add=lambda _o: None))

    monkeypatch.setattr(categories, "_iter_pos", lambda _h: [src_pos])
    monkeypatch.setattr(categories, "_as_pos", lambda p: p)
    monkeypatch.setattr(
        categories, "_guid_str_from",
        lambda obj: getattr(obj, "guid", "") or "",
    )
    monkeypatch.setattr(
        categories, "_resolve_target_pos",
        lambda *a, **k: target_pos,
    )
    monkeypatch.setattr(categories, "_safe_add_to_owner", lambda *a, **k: None)
    monkeypatch.setattr(
        categories, "_copy_multistrings_ws_mapped",
        lambda *a, **k: None,
    )

    class _Cache:
        DefaultAnalWs = 1

    source = object()
    factory_obj = type("F", (), {"Create": staticmethod(lambda _g: new_slot)})()

    class _Target:
        Cache = _Cache()

        @staticmethod
        def GetFactory(_iface):
            return factory_obj

    target = _Target()
    ctx = RunContext(
        source_handle=source,
        source_project_name="S",
        source_project_path="/s",
        target_handle=target,
        target_project_name="T",
        target_project_path="/t",
        run_id="GT-test",
        started_at="2026-12-22T00:00:00",
    )
    if dropped is not None:
        object.__setattr__(ctx, "_dropped", dropped)
    if exec_skips is not None:
        object.__setattr__(ctx, "_exec_skips", exec_skips)

    # Optional must exist and land: this test isolates the Carrier B
    # failure, and a missing Optional is now itself a reported
    # WRITE_FAILED (reporting ratchet), which would add a second drop.
    new_slot = SimpleNamespace(Optional=False)

    lcm = types.ModuleType("SIL.LCModel")
    lcm.IMoInflAffixSlotFactory = lambda raw: raw
    lcm.IMoInflAffixSlot = lambda o: o
    lcm.ICmObject = lambda o: o
    txt = types.ModuleType("SIL.LCModel.Core.Text")
    txt.TsStringUtils = object()
    sysmod = types.ModuleType("System")
    sysmod.Guid = type("G", (), {"Parse": staticmethod(lambda s: s)})

    monkeypatch.setattr(
        "gramtrans.Lib.residue.apply_carrier_b",
        MagicMock(side_effect=carrier_side_effect),
    )

    action = PlannedAction(
        category=GrammarCategory.SLOTS,
        source_guid=slot_guid,
        intended_target_guid=slot_guid,
        summary="t",
    )
    with patch.dict(
        "sys.modules",
        {
            "SIL": types.ModuleType("SIL"),
            "SIL.LCModel": lcm,
            "SIL.LCModel.Core.Text": txt,
            "System": sysmod,
        },
    ):
        categories.slots_execute_action(
            action, ctx, WSMapping(entries=()), "tag")


def test_slot_carrier_b_reaches_exec_skips_when_dropped_none(monkeypatch):
    exec_skips: list = []
    slot_guid = "slot-carrier-597a"
    _run_carrier_failure(
        monkeypatch,
        dropped=None,
        exec_skips=exec_skips,
        slot_guid=slot_guid,
        carrier_side_effect=RuntimeError("stamp failed"),
    )
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.SLOTS
    assert skip.source_guid == slot_guid
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "ImportResidue" in skip.detail
    assert "stamp failed" in skip.detail


def test_slot_carrier_b_reaches_dropped_when_wired(monkeypatch):
    dropped: list[DroppedItemRecord] = []
    exec_skips: list = []
    slot_guid = "slot-carrier-597b"
    _run_carrier_failure(
        monkeypatch,
        dropped=dropped,
        exec_skips=exec_skips,
        slot_guid=slot_guid,
        carrier_side_effect=ValueError("no desc"),
    )
    assert len(dropped) == 1
    rec = dropped[0]
    assert rec.owner_kind == "MoInflAffixSlot"
    assert rec.field_name == "ImportResidue"
    assert rec.owner_guid == slot_guid
    assert "no desc" in rec.reason
    assert exec_skips == []