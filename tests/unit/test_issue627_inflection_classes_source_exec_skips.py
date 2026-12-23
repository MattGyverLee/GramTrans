"""Issue #627 — missing source inflection class reaches extra_skips."""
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


class _IC:
    def __init__(self, guid: str):
        self.guid = guid


class _POS:
    def __init__(self, guid: str, infl_classes=()):
        self.guid = guid
        self.InflectionClassesOC = list(infl_classes)


class _POSOps:
    def __init__(self, poses):
        self._poses = list(poses)

    def GetAll(self, recursive=True):
        return self._poses


class _Proj:
    def __init__(self, poses=()):
        self.POS = _POSOps(poses)


def test_inflection_classes_missing_source_object_sinks_to_exec_skips(monkeypatch):
    monkeypatch.setattr(
        categories,
        "_guid_str_from",
        lambda o: str(getattr(o, "guid", "")).lower(),
    )
    ident = lambda o: o  # noqa: E731
    fake_lcm = types.ModuleType("SIL.LCModel")
    for n in ("IMoInflClassFactory", "IMoInflClass", "IPartOfSpeech", "ICmObject"):
        setattr(fake_lcm, n, ident)
    fake_system = types.ModuleType("System")
    fake_system.Guid = type("G", (), {"Parse": staticmethod(lambda s: s)})
    sys.modules.setdefault("SIL", types.ModuleType("SIL"))
    monkeypatch.setitem(sys.modules, "SIL.LCModel", fake_lcm)
    monkeypatch.setitem(sys.modules, "System", fake_system)

    src = _Proj([_POS("pos-a", [_IC("ic-other")])])
    tgt = _Proj([_POS("pos-a", [])])
    exec_skips = []
    ctx = RunContext(
        source_handle=src,
        source_project_name="S",
        source_project_path="/s",
        target_handle=tgt,
        target_project_name="T",
        target_project_path="/t",
        run_id="GT-20261223-045100",
        started_at="2026-12-23T04:51:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)
    missing_guid = "ic-missing"
    action = PlannedAction(
        category=GrammarCategory.INFLECTION_CLASSES,
        source_guid=missing_guid,
        intended_target_guid=missing_guid,
        summary="x",
    )

    result = categories.inflection_classes_execute_action(
        action, ctx, WSMapping(), None,
    )

    assert isinstance(result, ActionOutcome)
    assert result.status == "skipped"
    assert result.recorded is True
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.INFLECTION_CLASSES
    assert sk.source_guid == missing_guid
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "not found in the source project" in sk.detail