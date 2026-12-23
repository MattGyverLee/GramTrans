"""Issue #637 — missing source inflection feature reaches exec_skips."""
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


class _InfFeatOps:
    def FeatureGetAll(self):
        return []


class _Proj:
    def __init__(self):
        self.InflectionFeatures = _InfFeatOps()


def test_inflection_features_missing_source_object_sinks_to_exec_skips():
    src = _Proj()
    exec_skips = []
    ctx = RunContext(
        source_handle=src,
        source_project_name="S",
        source_project_path="/s",
        target_handle=object(),
        target_project_name="T",
        target_project_path="/t",
        run_id="GT-20261223-095000",
        started_at="2026-12-23T09:50:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)
    missing_guid = "if-missing"
    action = PlannedAction(
        category=GrammarCategory.INFLECTION_FEATURES,
        source_guid=missing_guid,
        intended_target_guid=missing_guid,
        summary="x",
    )

    result = categories.inflection_features_execute_action(
        action, ctx, WSMapping(), None,
    )

    assert isinstance(result, ActionOutcome)
    assert result.status == "skipped"
    assert result.recorded is True
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.INFLECTION_FEATURES
    assert skip.source_guid == missing_guid
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "inflection feature" in skip.detail