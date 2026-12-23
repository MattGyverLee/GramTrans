"""Issue #639 — missing source feature structure type reaches exec_skips."""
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


class _FeatStrucType:
    def __init__(self, guid: str):
        self.guid = guid


class _TypesOC:
    def __init__(self, types=()):
        self._types = list(types)

    def __iter__(self):
        return iter(self._types)


class _MsFeatureSystem:
    def __init__(self, types=()):
        self.TypesOC = _TypesOC(types)


class _LangProject:
    def __init__(self, types=()):
        self.MsFeatureSystemOA = _MsFeatureSystem(types)


class _Cache:
    def __init__(self, types=()):
        self.LangProject = _LangProject(types)


class _Proj:
    def __init__(self, types=()):
        self.Cache = _Cache(types)


def test_feature_struct_types_missing_source_object_sinks_to_exec_skips(monkeypatch):
    monkeypatch.setattr(categories, "_guid_str_from",
                        lambda o: str(getattr(o, "guid", "")).lower())

    src = _Proj([_FeatStrucType("type-other")])
    tgt = _Proj([])
    exec_skips = []
    ctx = RunContext(
        source_handle=src, source_project_name="S", source_project_path="/s",
        target_handle=tgt, target_project_name="T", target_project_path="/t",
        run_id="GT-20261223-105400", started_at="2026-12-23T10:54:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)
    missing_guid = "type-missing"
    action = PlannedAction(
        category=GrammarCategory.FEATURE_STRUCT_TYPES,
        source_guid=missing_guid,
        intended_target_guid=missing_guid,
        summary="x",
    )

    result = categories.feature_struct_types_execute_action(
        action, ctx, WSMapping(), None)

    assert isinstance(result, ActionOutcome)
    assert result.status == "skipped"
    assert result.recorded is True
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.FEATURE_STRUCT_TYPES
    assert sk.source_guid == missing_guid
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "not found in the source project" in sk.detail