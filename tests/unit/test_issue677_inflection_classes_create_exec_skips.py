"""Issue #677: inflection class factory.Create failure reaches exec_skips."""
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


class _IC:
    def __init__(self, guid: str):
        self.guid = guid


class _POS:
    def __init__(self, guid: str, infl_classes=()):
        self.guid = guid
        self.InflectionClassesOC = (
            _Coll(infl_classes) if not isinstance(infl_classes, _Coll) else infl_classes
        )


class _InflectOps:
    def GetSyncableProperties(self, _ic):
        return {}

    def ApplySyncableProperties(self, *_a, **_k):
        return None


class _Factory:
    def Create(self, _guid):
        raise RuntimeError("duplicate guid collision")


def test_infl_class_create_failure_sinks_to_exec_skips(monkeypatch):
    ident = lambda o: o  # noqa: E731
    fake_lcm = types.ModuleType("SIL.LCModel")
    for n in ("IMoInflClassFactory", "IMoInflClass"):
        setattr(fake_lcm, n, ident)
    fake_system = types.ModuleType("System")
    fake_system.Guid = type("G", (), {"Parse": staticmethod(lambda s: s)})
    sys.modules.setdefault("SIL", types.ModuleType("SIL"))
    monkeypatch.setitem(sys.modules, "SIL.LCModel", fake_lcm)
    monkeypatch.setitem(sys.modules, "System", fake_system)

    monkeypatch.setattr(categories, "_guid_str_from",
                        lambda o: str(getattr(o, "guid", "")).lower())
    monkeypatch.setattr(categories, "_as_pos", ident)
    monkeypatch.setattr(categories, "_iter_pos", lambda h: h.POS._poses)
    monkeypatch.setattr(categories, "_inflection_classes_from_pos",
                        lambda pos: pos.InflectionClassesOC)
    monkeypatch.setattr(categories, "_resolve_target_pos",
                        lambda *a, **k: a[0].POS._poses[0])

    ic_guid = "ic-create-fail-677"
    pos_guid = "pos-owner-677"
    src_ic = _IC(ic_guid)
    src_pos = _POS(pos_guid, [src_ic])
    tgt_pos = _POS(pos_guid, [])
    infl_ops = _InflectOps()
    src = types.SimpleNamespace(
        POS=types.SimpleNamespace(_poses=[src_pos]),
        InflectionFeatures=infl_ops,
    )
    cache = types.SimpleNamespace(
        DefaultAnalWs="en",
        ServiceLocator=types.SimpleNamespace(
            GetService=lambda _iface: _Factory(),
        ),
    )
    tgt = types.SimpleNamespace(
        Cache=cache,
        POS=types.SimpleNamespace(_poses=[tgt_pos]),
        InflectionFeatures=infl_ops,
    )

    exec_skips = []
    ctx = RunContext(
        source_handle=src,
        source_project_name="S",
        source_project_path="/s",
        target_handle=tgt,
        target_project_name="T",
        target_project_path="/t",
        run_id="GT-677",
        started_at="2026-12-24T05:49:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)

    action = PlannedAction(
        category=GrammarCategory.INFLECTION_CLASSES,
        source_guid=ic_guid,
        intended_target_guid=ic_guid,
        summary="infl",
    )

    outcome = categories.inflection_classes_execute_action(
        action, ctx, WSMapping(), None)

    assert isinstance(outcome, ActionOutcome)
    assert outcome.recorded is True
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category is GrammarCategory.INFLECTION_CLASSES
    assert skip.source_guid == ic_guid
    assert skip.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "IMoInflClassFactory" in skip.detail
    assert "duplicate guid collision" in skip.detail
    assert len(tgt_pos.InflectionClassesOC) == 0