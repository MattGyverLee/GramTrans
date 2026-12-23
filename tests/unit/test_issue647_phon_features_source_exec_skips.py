"""Issue #647 — missing source phonological feature reaches exec_skips."""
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
    def __init__(self, phon_features=()):
        self.PhonFeatures = _Ops(phon_features)


def test_phonological_features_missing_source_object_sinks_to_exec_skips(monkeypatch):
    monkeypatch.setattr(categories, "_guid_str_from",
                        lambda o: str(getattr(o, "guid", "")).lower())

    src = _Proj([_Item("pft-other")])
    tgt = _Proj([])
    exec_skips = []
    ctx = RunContext(
        source_handle=src, source_project_name="S", source_project_path="/s",
        target_handle=tgt, target_project_name="T", target_project_path="/t",
        run_id="GT-20261223-145100", started_at="2026-12-23T14:51:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)
    missing_guid = "pft-missing"
    action = PlannedAction(
        category=GrammarCategory.PHONOLOGICAL_FEATURES,
        source_guid=missing_guid,
        intended_target_guid=missing_guid,
        summary="x",
    )

    result = categories.phonological_features_execute_action(action, ctx, WSMapping(), None)

    assert isinstance(result, ActionOutcome)
    assert result.status == "skipped"
    assert result.recorded is True
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.PHONOLOGICAL_FEATURES
    assert sk.source_guid == missing_guid
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "not found in the source project" in sk.detail