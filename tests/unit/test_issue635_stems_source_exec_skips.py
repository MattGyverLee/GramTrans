"""Issue #635 — missing source stem LexEntry reaches exec_skips."""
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


def test_stems_missing_source_object_sinks_to_exec_skips(monkeypatch):
    monkeypatch.setattr(categories, "_iter_lex_entries", lambda s: ())
    exec_skips = []
    ctx = RunContext(
        source_handle=object(),
        source_project_name="S",
        source_project_path="/s",
        target_handle=object(),
        target_project_name="T",
        target_project_path="/t",
        run_id="GT-20261223-085000",
        started_at="2026-12-23T08:50:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)
    missing_guid = "stem-missing"
    action = PlannedAction(
        category=GrammarCategory.STEMS,
        source_guid=missing_guid,
        intended_target_guid=missing_guid,
        summary="x",
    )

    result = categories.stems_execute_action(
        action, ctx, WSMapping(), None,
    )

    assert isinstance(result, ActionOutcome)
    assert result.status == "skipped"
    assert result.recorded is True
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.STEMS
    assert skip.source_guid == missing_guid
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "stem LexEntry" in skip.detail