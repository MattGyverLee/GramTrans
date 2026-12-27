"""Issue #661 — missing source adhoc/compound rule reaches exec_skips."""
from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    ActionOutcome,
    GrammarCategory,
    PlannedAction,
    SkipReason,
    WSMapping,
)


def test_adhoc_compound_rules_missing_source_object_sinks_to_exec_skips(monkeypatch):
    monkeypatch.setattr(categories, "_rules_enumerate_all", lambda _src: iter(()))

    exec_skips = []
    ctx = SimpleNamespace(
        source_handle=object(),
        target_handle=object(),
        _exec_skips=exec_skips,
    )
    missing_guid = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    action = PlannedAction(
        category=GrammarCategory.ADHOC_COMPOUND_RULES,
        source_guid=missing_guid,
        intended_target_guid=missing_guid,
        summary="t",
    )

    outcome = categories.adhoc_compound_rules_execute_action(
        action, ctx, WSMapping(entries=()), "tag",
    )

    assert isinstance(outcome, ActionOutcome)
    assert outcome.recorded is True
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.ADHOC_COMPOUND_RULES
    assert skip.source_guid == missing_guid
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED