"""Issue #621 — malformed pos::feat compound key reaches extra_skips."""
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


def test_pos_inflfeats_malformed_compound_sinks_to_exec_skips():
    exec_skips = []
    ctx = RunContext(
        source_handle=object(),
        source_project_name="S",
        source_project_path="/s",
        target_handle=object(),
        target_project_name="T",
        target_project_path="/t",
        run_id="GT-20261223-015000",
        started_at="2026-12-23T01:50:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)
    bad_key = "no-separator-here"
    action = PlannedAction(
        category=GrammarCategory.POS_INFLECTABLE_FEATS,
        source_guid=bad_key,
        intended_target_guid=bad_key,
        summary="x",
    )

    result = categories.pos_inflectable_feats_execute_action(
        action, ctx, WSMapping(), None,
    )

    assert isinstance(result, ActionOutcome)
    assert result.status == "skipped"
    assert result.recorded is True
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.POS_INFLECTABLE_FEATS
    assert sk.source_guid == bad_key
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "pos::feat" in sk.detail