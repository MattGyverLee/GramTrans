"""Issue #705: affix slot factory.Create failure reaches exec_skips."""
from __future__ import annotations

import sys
import types

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    ActionOutcome,
    GrammarCategory,
    PlannedAction,
    RunContext,
    SkipReason,
    WSMapping,
)


class _Coll(list):
    def Add(self, o):
        self.append(o)


class _Slot:
    def __init__(self, guid: str):
        self.guid = guid
        self.Optional = False


class _POS:
    def __init__(self, guid: str, slots=()):
        self.guid = guid
        self.AffixSlotsOC = (
            _Coll(slots) if not isinstance(slots, _Coll) else slots
        )


class _Factory:
    def __init__(self, *, raise_on_create: Exception | None = None):
        self._raise = raise_on_create

    def Create(self, _guid):
        if self._raise is not None:
            raise self._raise
        return object()


def test_slot_create_failure_sinks_to_exec_skips(monkeypatch):
    ident = lambda o: o  # noqa: E731
    fake_lcm = types.ModuleType("SIL.LCModel")
    for n in ("IMoInflAffixSlotFactory", "IMoInflAffixSlot", "ICmObject"):
        setattr(fake_lcm, n, ident)
    fake_core = types.ModuleType("SIL.LCModel.Core.Text")
    fake_core.TsStringUtils = types.SimpleNamespace()
    fake_system = types.ModuleType("System")
    fake_system.Guid = type("G", (), {"Parse": staticmethod(lambda s: s)})
    sys.modules.setdefault("SIL", types.ModuleType("SIL"))
    monkeypatch.setitem(sys.modules, "SIL.LCModel", fake_lcm)
    monkeypatch.setitem(sys.modules, "SIL.LCModel.Core.Text", fake_core)
    monkeypatch.setitem(sys.modules, "System", fake_system)

    monkeypatch.setattr(categories, "_guid_str_from",
                        lambda o: str(getattr(o, "guid", "")).lower())
    monkeypatch.setattr(categories, "_as_pos", ident)
    monkeypatch.setattr(categories, "_iter_pos", lambda h: h.POS._poses)
    monkeypatch.setattr(categories, "_resolve_target_pos",
                        lambda *a, **k: a[0].POS._poses[0])
    monkeypatch.setattr(categories, "_copy_multistrings_ws_mapped",
                        lambda *_a, **_k: None)
    monkeypatch.setattr(
        "gramtrans.Lib.residue.apply_carrier_b",
        lambda *_a, **_k: None,
    )

    slot_guid = "slot-create-fail-705"
    pos_guid = "pos-owner-705"
    src_slot = _Slot(slot_guid)
    src_pos = _POS(pos_guid, [src_slot])
    tgt_pos = _POS(pos_guid, [])
    bad_factory = _Factory(raise_on_create=RuntimeError("duplicate guid collision"))

    def _get_factory(_iface):
        return bad_factory

    cache = types.SimpleNamespace(DefaultAnalWs="en")
    src = types.SimpleNamespace(POS=types.SimpleNamespace(_poses=[src_pos]))
    tgt = types.SimpleNamespace(
        Cache=cache,
        POS=types.SimpleNamespace(_poses=[tgt_pos]),
        GetFactory=_get_factory,
    )

    exec_skips = []
    ctx = RunContext(
        source_handle=src,
        source_project_name="S",
        source_project_path="/s",
        target_handle=tgt,
        target_project_name="T",
        target_project_path="/t",
        run_id="GT-705",
        started_at="2026-12-24T19:52:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)
    action = PlannedAction(
        category=GrammarCategory.SLOTS,
        source_guid=slot_guid,
        intended_target_guid=slot_guid,
        summary="x",
    )

    result = categories.slots_execute_action(action, ctx, WSMapping(), None)

    assert isinstance(result, ActionOutcome)
    assert result.status == "skipped"
    assert result.recorded is True
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.SLOTS
    assert sk.source_guid == slot_guid
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "IMoInflAffixSlotFactory" in sk.detail


def test_slot_create_failure_reraises_when_exec_skips_unwired(monkeypatch):
    ident = lambda o: o  # noqa: E731
    fake_lcm = types.ModuleType("SIL.LCModel")
    for n in ("IMoInflAffixSlotFactory", "IMoInflAffixSlot", "ICmObject"):
        setattr(fake_lcm, n, ident)
    fake_core = types.ModuleType("SIL.LCModel.Core.Text")
    fake_core.TsStringUtils = types.SimpleNamespace()
    fake_system = types.ModuleType("System")
    fake_system.Guid = type("G", (), {"Parse": staticmethod(lambda s: s)})
    monkeypatch.setitem(sys.modules, "SIL.LCModel", fake_lcm)
    monkeypatch.setitem(sys.modules, "SIL.LCModel.Core.Text", fake_core)
    monkeypatch.setitem(sys.modules, "System", fake_system)

    monkeypatch.setattr(categories, "_guid_str_from",
                        lambda o: str(getattr(o, "guid", "")).lower())
    monkeypatch.setattr(categories, "_as_pos", ident)
    monkeypatch.setattr(categories, "_iter_pos", lambda h: h.POS._poses)
    monkeypatch.setattr(categories, "_resolve_target_pos",
                        lambda *a, **k: a[0].POS._poses[0])

    slot_guid = "slot-create-fail-705b"
    pos_guid = "pos-owner-705b"
    src_slot = _Slot(slot_guid)
    src_pos = _POS(pos_guid, [src_slot])
    tgt_pos = _POS(pos_guid, [])
    bad_factory = _Factory(raise_on_create=RuntimeError("boom"))

    def _get_factory(_iface):
        return bad_factory

    cache = types.SimpleNamespace(DefaultAnalWs="en")
    src = types.SimpleNamespace(POS=types.SimpleNamespace(_poses=[src_pos]))
    tgt = types.SimpleNamespace(
        Cache=cache,
        POS=types.SimpleNamespace(_poses=[tgt_pos]),
        GetFactory=_get_factory,
    )
    ctx = RunContext(
        source_handle=src,
        source_project_name="S",
        source_project_path="/s",
        target_handle=tgt,
        target_project_name="T",
        target_project_path="/t",
        run_id="GT-705b",
        started_at="2026-12-24T19:52:01",
    )
    action = PlannedAction(
        category=GrammarCategory.SLOTS,
        source_guid=slot_guid,
        intended_target_guid=slot_guid,
        summary="x",
    )

    try:
        categories.slots_execute_action(action, ctx, WSMapping(), None)
    except RuntimeError as e:
        assert "IMoInflAffixSlotFactory" in str(e)
    else:
        raise AssertionError("expected RuntimeError when exec_skips unwired")