"""Issue #663 — unrecognised adhoc/compound rule subclass reaches exec_skips."""
from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    ActionOutcome,
    GrammarCategory,
    PlannedAction,
    RunContext,
    SkipReason,
    WSMapping,
)


class _UnknownSubclassRule:
    guid = "unknown-rule-guid"
    ClassName = "MoFutureAdhocRule"
    class_name = "MoFutureAdhocRule"


def test_unrecognised_subclass_sinks_to_exec_skips(monkeypatch):
    rule = _UnknownSubclassRule()
    src = SimpleNamespace()
    tgt = SimpleNamespace()
    exec_skips = []
    ctx = RunContext(
        source_handle=src,
        source_project_name="Src",
        source_project_path="/s",
        target_handle=tgt,
        target_project_name="Tgt",
        target_project_path="/t",
        run_id="GT-663",
        started_at="2026-12-23T00:00:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)

    monkeypatch.setattr(
        categories, "_rules_enumerate_all", lambda _src: (rule,))
    monkeypatch.setattr(categories, "_guid_str_from", lambda obj: obj.guid)

    action = PlannedAction(
        category=GrammarCategory.ADHOC_COMPOUND_RULES,
        source_guid=rule.guid,
        intended_target_guid=rule.guid,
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
    assert skip.source_guid == rule.guid
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "MoFutureAdhocRule" in skip.detail