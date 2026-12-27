"""Issue #617 — missing ExceptionFeaturesOC on target POS reaches extra_skips."""
from __future__ import annotations

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    ActionOutcome,
    GrammarCategory,
    PlannedAction,
    RunContext,
    SkipReason,
    WSMapping,
)


class _FakeVal:
    def __init__(self, guid: str) -> None:
        self.guid = guid


class _FakePOSNoExcOC:
    """Resolved target POS without ExceptionFeaturesOC (proxy / binding gap)."""

    def __init__(self, guid: str) -> None:
        self.guid = guid


class _FakePOSOps:
    def __init__(self, poses=()) -> None:
        self._poses = list(poses)

    def GetAll(self, recursive=True):
        return list(self._poses)


class _FakeClosedFeature:
    def __init__(self, guid: str, values=()) -> None:
        self.guid = guid
        self.ValuesOC = list(values)


class _FakeTgtProject:
    def __init__(self, poses=(), features=()) -> None:
        self.POS = _FakePOSOps(poses)
        fs = type("FS", (), {"FeaturesOC": list(features)})()
        lp = type("LP", (), {"MsFeatureSystemOA": fs})()
        self.Cache = type("Cache", (), {"LangProject": lp})()


def test_exception_features_missing_oc_sinks_to_exec_skips(monkeypatch):
    monkeypatch.setattr(
        categories, "_guid_str_from",
        lambda o: str(getattr(o, "guid", "")).lower(),
    )
    pos = _FakePOSNoExcOC("pos-a")
    val = _FakeVal("v-617")
    tgt = _FakeTgtProject(
        poses=(pos,),
        features=(_FakeClosedFeature("f-1", (val,)),),
    )
    exec_skips = []
    ctx = RunContext(
        source_handle=_FakeTgtProject(poses=(pos,)),
        source_project_name="S",
        source_project_path="/s",
        target_handle=tgt,
        target_project_name="T",
        target_project_path="/t",
        run_id="GT-20261222-234900",
        started_at="2026-12-22T23:49:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)
    compound = "pos-a::v-617"
    action = PlannedAction(
        category=GrammarCategory.EXCEPTION_FEATURES,
        source_guid=compound,
        intended_target_guid=compound,
        summary="x",
    )

    result = categories.exception_features_execute_action(
        action, ctx, WSMapping(), None,
    )

    assert isinstance(result, ActionOutcome)
    assert result.status == "skipped"
    assert result.recorded is True
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.EXCEPTION_FEATURES
    assert sk.source_guid == compound
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "ExceptionFeaturesOC unavailable" in sk.detail