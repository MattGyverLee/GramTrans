"""Issue #804 — unsupported phon-rule subclass reaches exec_skips."""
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


class _Rule:
    def __init__(self, guid: str, class_name: str) -> None:
        self.guid = guid
        self.ClassName = class_name


class _Ops:
    def __init__(self, items=()):
        self._items = list(items)

    def GetAll(self):
        return list(self._items)


class _Proj:
    def __init__(self, rules=()):
        self.PhonRules = _Ops(rules)


def test_unsupported_subclass_sinks_to_exec_skips(monkeypatch):
    monkeypatch.setattr(categories, "_guid_str_from",
                        lambda o: str(getattr(o, "guid", "")).lower())

    src_guid = "rule-future-1"
    src = _Proj([_Rule(src_guid, "PhFutureRule")])
    tgt = object()
    exec_skips = []
    ctx = RunContext(
        source_handle=src,
        source_project_name="S",
        source_project_path="/s",
        target_handle=tgt,
        target_project_name="T",
        target_project_path="/t",
        run_id="GT-20261227-120000",
        started_at="2026-12-27T12:00:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)

    action = PlannedAction(
        category=GrammarCategory.PHONOLOGICAL_RULES,
        source_guid=src_guid,
        intended_target_guid=src_guid,
        summary="x",
    )

    result = categories.phonological_rules_execute_action(
        action, ctx, WSMapping(), None)

    assert isinstance(result, ActionOutcome)
    assert result.recorded is True
    assert len(exec_skips) == 1
    assert exec_skips[0].category is GrammarCategory.PHONOLOGICAL_RULES
    assert exec_skips[0].source_guid == src_guid
    assert exec_skips[0].reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "PhFutureRule" in exec_skips[0].detail