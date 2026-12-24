"""Issue #669: POS factory.Create failure reaches exec_skips."""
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


class _POS:
    def __init__(self, guid: str, owner=None):
        self.guid = guid
        self.Owner = owner


class _POSOps:
    def __init__(self, poses):
        self._poses = list(poses)

    def GetAll(self, recursive=True):
        return self._poses

    def GetSyncableProperties(self, _pos):
        return {}

    def ApplySyncableProperties(self, *_a, **_k):
        return None


class _Cache:
    DefaultAnalWs = "en"


class _LP:
    PartsOfSpeechOA = object()


class _Tgt:
    def __init__(self):
        self.Cache = _Cache()
        self.Cache.LangProject = _LP()
        self.POS = _POSOps([])

    def GetFactory(self, _iface):
        return _Factory()


class _Factory:
    def Create(self, _guid, _owner):
        raise RuntimeError("duplicate guid collision")


def test_top_level_create_failure_sinks_to_exec_skips(monkeypatch):
    fake_lcm = types.ModuleType("SIL.LCModel")
    fake_lcm.IPartOfSpeechFactory = lambda f: f
    fake_lcm.ICmPossibilityList = lambda _oa: object()
    fake_system = types.ModuleType("System")
    fake_system.Guid = type("G", (), {"Parse": staticmethod(lambda s: s)})
    sys.modules.setdefault("SIL", types.ModuleType("SIL"))
    monkeypatch.setitem(sys.modules, "SIL.LCModel", fake_lcm)
    monkeypatch.setitem(sys.modules, "System", fake_system)

    monkeypatch.setattr(categories, "_guid_str_from",
                        lambda o: str(getattr(o, "guid", "")).lower())
    monkeypatch.setattr(categories, "_target_has_guid", lambda _it, _g: False)

    pos_guid = "pos-create-fail-669"
    src = types.SimpleNamespace(POS=_POSOps([_POS(pos_guid)]))
    tgt = _Tgt()
    exec_skips = []
    ctx = RunContext(
        source_handle=src,
        source_project_name="S",
        source_project_path="/s",
        target_handle=tgt,
        target_project_name="T",
        target_project_path="/t",
        run_id="GT-669",
        started_at="2026-12-24T01:52:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)

    action = PlannedAction(
        category=GrammarCategory.GRAM_CATEGORIES,
        source_guid=pos_guid,
        intended_target_guid=pos_guid,
        summary="noun",
    )

    outcome = categories.gram_categories_execute_action(
        action, ctx, WSMapping(), None)

    assert isinstance(outcome, ActionOutcome)
    assert outcome.recorded is True
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category is GrammarCategory.GRAM_CATEGORIES
    assert skip.source_guid == pos_guid
    assert skip.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "Create(Guid, ICmPossibilityList)" in skip.detail
    assert "duplicate guid collision" in skip.detail