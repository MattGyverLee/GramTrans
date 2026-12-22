"""Issue #611: inflection_classes_execute_action sync/Carrier B reaches exec_skips."""
from __future__ import annotations

import sys
import types
from types import SimpleNamespace
from unittest.mock import MagicMock

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    PlannedAction,
    SkipReason,
    WSMapping,
)


class _FakePOS:
    def __init__(self, guid: str) -> None:
        self.guid = guid.lower()
        self.InflectionClassesOC = []
        self.Owner = None


class _FakeInflClass:
    def __init__(self, guid: str, owner: _FakePOS) -> None:
        self.guid = guid.lower()
        self.Owner = owner


def _run_carrier_failure(monkeypatch, *, dropped, exec_skips, ic_guid: str,
                         carrier_side_effect, sync_side_effect=None):
    src_owner = _FakePOS("pos-owner-611")
    src_ic = _FakeInflClass(ic_guid, src_owner)
    src_owner.InflectionClassesOC = [src_ic]
    tgt_owner = _FakePOS("pos-owner-611")
    owner_oc = SimpleNamespace(_items=[])
    tgt_owner.InflectionClassesOC = owner_oc
    new_ic = SimpleNamespace()

    monkeypatch.setattr(
        categories, "_guid_str_from",
        lambda obj: getattr(obj, "guid", "") or "",
    )
    monkeypatch.setattr(
        categories, "_resolve_target_pos",
        lambda *_a, **_k: tgt_owner,
    )

    class _InflectionFeatures:
        def GetSyncableProperties(self, _obj):
            if sync_side_effect is not None:
                raise sync_side_effect
            return {}

        def ApplySyncableProperties(self, *_a, **_k):
            if sync_side_effect is not None:
                raise sync_side_effect
            return None

    factory = SimpleNamespace(Create=lambda _g: new_ic)
    cache = SimpleNamespace(
        DefaultAnalWs=1,
        ServiceLocator=SimpleNamespace(
            GetService=lambda _cls: factory,
        ),
    )
    source = SimpleNamespace(
        POS=SimpleNamespace(GetAll=lambda recursive=True: [src_owner]),
        InflectionFeatures=_InflectionFeatures(),
    )
    target = SimpleNamespace(
        Cache=cache,
        POS=SimpleNamespace(GetAll=lambda recursive=True: [tgt_owner]),
        InflectionFeatures=_InflectionFeatures(),
    )

    fake_lcm = types.ModuleType("SIL.LCModel")
    fake_lcm.IMoInflClassFactory = lambda x: x
    fake_lcm.IMoInflClass = lambda x: x
    fake_system = types.ModuleType("System")
    fake_system.Guid = type("G", (), {"Parse": staticmethod(lambda s: s)})
    monkeypatch.setitem(sys.modules, "SIL", types.ModuleType("SIL"))
    monkeypatch.setitem(sys.modules, "SIL.LCModel", fake_lcm)
    monkeypatch.setitem(sys.modules, "System", fake_system)

    monkeypatch.setattr(
        categories, "_safe_add_to_owner",
        lambda obj, coll, *_a, **_k: coll._items.append(obj),
    )

    ctx = SimpleNamespace(
        source_handle=source,
        target_handle=target,
        _dropped=dropped,
        _exec_skips=exec_skips,
    )
    monkeypatch.setattr(
        "gramtrans.Lib.residue.apply_carrier_b",
        MagicMock(side_effect=carrier_side_effect),
    )
    action = PlannedAction(
        category=GrammarCategory.INFLECTION_CLASSES,
        source_guid=ic_guid,
        intended_target_guid=ic_guid,
        summary="t",
    )
    return categories.inflection_classes_execute_action(
        action, ctx, WSMapping(entries=()), "tag",
    )


def test_infl_class_carrier_b_reaches_exec_skips_when_dropped_none(monkeypatch):
    exec_skips: list = []
    ic_guid = "infl-class-carrier-611a"
    _run_carrier_failure(
        monkeypatch,
        dropped=None,
        exec_skips=exec_skips,
        ic_guid=ic_guid,
        carrier_side_effect=RuntimeError("stamp failed"),
    )
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.INFLECTION_CLASSES
    assert skip.source_guid == ic_guid.lower()
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "ImportResidue" in skip.detail
    assert "stamp failed" in skip.detail


def test_infl_class_carrier_b_reaches_dropped_when_wired(monkeypatch):
    dropped: list[DroppedItemRecord] = []
    exec_skips: list = []
    ic_guid = "infl-class-carrier-611b"
    _run_carrier_failure(
        monkeypatch,
        dropped=dropped,
        exec_skips=exec_skips,
        ic_guid=ic_guid,
        carrier_side_effect=ValueError("no desc"),
    )
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "ImportResidue"
    assert rec.owner_kind == "MoInflClass"
    assert "Carrier B residue stamp failed" in rec.reason
    assert len(exec_skips) == 0


def test_infl_class_sync_failure_reaches_exec_skips_when_dropped_none(monkeypatch):
    exec_skips: list = []
    ic_guid = "infl-class-sync-611c"
    _run_carrier_failure(
        monkeypatch,
        dropped=None,
        exec_skips=exec_skips,
        ic_guid=ic_guid,
        carrier_side_effect=None,
        sync_side_effect=TypeError("sync boom"),
    )
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.INFLECTION_CLASSES
    assert "SyncableProperties" in skip.detail
    assert "sync boom" in skip.detail