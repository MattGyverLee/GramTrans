"""Issue #695: phon feat struct type factory.Create failure reaches exec_skips."""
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


class _FakeRefSeq(list):
    def Add(self, o):
        self.append(o)


class _FakePhFeatureSystem:
    def __init__(self):
        self.TypesOC = _FakeRefSeq()
        self.FeaturesOC = _FakeRefSeq()


class _FakeFeatStrucType:
    def __init__(self, guid: str):
        self.guid = guid
        self.Guid = guid
        self.FeaturesRS = _FakeRefSeq()


class _FailingFactory:
    def Create(self, _guid):
        raise RuntimeError("duplicate guid collision")


def test_phon_feat_type_create_failure_sinks_to_exec_skips(monkeypatch):
    fake_lcm = types.ModuleType("SIL.LCModel")
    for n in ("IFsFeatStrucTypeFactory", "IFsFeatStrucType"):
        setattr(fake_lcm, n, lambda raw: raw)
    fake_system = types.ModuleType("System")
    fake_system.Guid = type("G", (), {"Parse": staticmethod(lambda s: s)})
    sys.modules.setdefault("SIL", types.ModuleType("SIL"))
    monkeypatch.setitem(sys.modules, "SIL.LCModel", fake_lcm)
    monkeypatch.setitem(sys.modules, "System", fake_system)

    type_guid = "phon-fst-create-fail-695"
    src_type = _FakeFeatStrucType(type_guid)
    ph_fs = _FakePhFeatureSystem()
    ph_fs.TypesOC.append(src_type)
    cache = types.SimpleNamespace(
        LangProject=types.SimpleNamespace(PhFeatureSystemOA=ph_fs),
        DefaultAnalWs="en",
        ServiceLocator=types.SimpleNamespace(
            GetService=lambda _iface: _FailingFactory(),
        ),
    )
    src = types.SimpleNamespace(Cache=cache)
    tgt_ph_fs = _FakePhFeatureSystem()
    tgt_cache = types.SimpleNamespace(
        LangProject=types.SimpleNamespace(PhFeatureSystemOA=tgt_ph_fs),
        DefaultAnalWs="en",
        ServiceLocator=types.SimpleNamespace(
            GetService=lambda _iface: _FailingFactory(),
        ),
    )
    tgt = types.SimpleNamespace(Cache=tgt_cache)

    monkeypatch.setattr(categories, "_guid_str_from",
                        lambda o: str(getattr(o, "guid", "")).lower())
    monkeypatch.setattr(categories, "_copy_multistrings_ws_mapped",
                        lambda *a, **k: None)

    exec_skips = []
    ctx = RunContext(
        source_handle=src,
        source_project_name="S",
        source_project_path="/s",
        target_handle=tgt,
        target_project_name="T",
        target_project_path="/t",
        run_id="GT-695",
        started_at="2026-12-24T14:53:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)

    action = PlannedAction(
        category=GrammarCategory.PHON_FEAT_TYPES,
        source_guid=type_guid,
        intended_target_guid=type_guid,
        summary="phon feat struct type",
    )

    outcome = categories.phon_feat_types_execute_action(
        action, ctx, WSMapping(), None)

    assert isinstance(outcome, ActionOutcome)
    assert outcome.recorded is True
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category is GrammarCategory.PHON_FEAT_TYPES
    assert skip.source_guid == type_guid
    assert skip.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "duplicate guid collision" in skip.detail
    assert len(tgt_ph_fs.TypesOC) == 0