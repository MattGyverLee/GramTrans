"""Issue #675: stem name factory.Create failure reaches exec_skips."""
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


class _SN:
    def __init__(self, guid: str):
        self.guid = guid


class _POS:
    def __init__(self, guid: str, stem_names=()):
        self.guid = guid
        self.StemNamesOC = _Coll(stem_names) if not isinstance(stem_names, _Coll) else stem_names


class _POSOps:
    def __init__(self, poses):
        self._poses = list(poses)

    def GetAll(self, recursive=True):
        return self._poses


class _Factory:
    def Create(self, _guid):
        raise RuntimeError("duplicate guid collision")


def test_stem_name_create_failure_sinks_to_exec_skips(monkeypatch):
    ident = lambda o: o  # noqa: E731
    fake_lcm = types.ModuleType("SIL.LCModel")
    for n in ("IMoStemNameFactory", "IMoStemName", "IPartOfSpeech", "ICmObject"):
        setattr(fake_lcm, n, ident)
    fake_lcm.ICmObject = lambda o: types.SimpleNamespace(Guid=getattr(o, "guid", o))
    fake_system = types.ModuleType("System")
    fake_system.Guid = type("G", (), {"Parse": staticmethod(lambda s: s)})
    sys.modules.setdefault("SIL", types.ModuleType("SIL"))
    monkeypatch.setitem(sys.modules, "SIL.LCModel", fake_lcm)
    monkeypatch.setitem(sys.modules, "System", fake_system)

    monkeypatch.setattr(categories, "_guid_str_from",
                        lambda o: str(getattr(o, "guid", "")).lower())
    monkeypatch.setattr(categories, "_shared_unwrap", ident)
    monkeypatch.setattr(categories, "_as_pos", ident)
    monkeypatch.setattr(categories, "_copy_multistrings_ws_mapped", lambda *a, **k: None)

    sn_guid = "sn-create-fail-675"
    pos_guid = "pos-owner-675"
    src_sn = _SN(sn_guid)
    src_pos = _POS(pos_guid, [src_sn])
    tgt_pos = _POS(pos_guid, [])
    src = types.SimpleNamespace(POS=_POSOps([src_pos]))
    cache = types.SimpleNamespace(
        DefaultAnalWs="en",
        ServiceLocator=types.SimpleNamespace(
            GetService=lambda _iface: _Factory(),
        ),
    )
    tgt = types.SimpleNamespace(Cache=cache, POS=_POSOps([tgt_pos]))

    exec_skips = []
    ctx = RunContext(
        source_handle=src,
        source_project_name="S",
        source_project_path="/s",
        target_handle=tgt,
        target_project_name="T",
        target_project_path="/t",
        run_id="GT-675",
        started_at="2026-12-24T04:49:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)

    action = PlannedAction(
        category=GrammarCategory.STEM_NAMES,
        source_guid=sn_guid,
        intended_target_guid=sn_guid,
        summary="stem",
    )

    outcome = categories.stem_names_execute_action(action, ctx, WSMapping(), None)

    assert isinstance(outcome, ActionOutcome)
    assert outcome.recorded is True
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category is GrammarCategory.STEM_NAMES
    assert skip.source_guid == sn_guid
    assert skip.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "IMoStemNameFactory" in skip.detail
    assert "duplicate guid collision" in skip.detail
    assert len(tgt_pos.StemNamesOC) == 0