"""Issue #651 — missing source phonological environment reaches exec_skips."""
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


class _Item:
    def __init__(self, guid: str):
        self.guid = guid


class _Ops:
    def __init__(self, items=()):
        self._items = list(items)

    def GetAll(self):
        return list(self._items)


class _Proj:
    def __init__(self, environments=()):
        self.Environments = _Ops(environments)


def test_ph_environment_missing_source_object_sinks_to_exec_skips(monkeypatch):
    monkeypatch.setattr(categories, "_guid_str_from",
                        lambda o: str(getattr(o, "guid", "")).lower())

    src = _Proj([_Item("env-other")])
    tgt = _Proj([])
    exec_skips = []
    ctx = RunContext(
        source_handle=src, source_project_name="S", source_project_path="/s",
        target_handle=tgt, target_project_name="T", target_project_path="/t",
        run_id="GT-20261223-164900", started_at="2026-12-23T16:49:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)
    missing_guid = "env-missing"
    action = PlannedAction(
        category=GrammarCategory.PH_ENVIRONMENT,
        source_guid=missing_guid,
        intended_target_guid=missing_guid,
        summary="x",
    )

    result = categories.ph_environment_execute_action(action, ctx, WSMapping(), None)

    assert isinstance(result, ActionOutcome)
    assert result.status == "skipped"
    assert result.recorded is True
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.PH_ENVIRONMENT
    assert sk.source_guid == missing_guid
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "not found in the source project" in sk.detail