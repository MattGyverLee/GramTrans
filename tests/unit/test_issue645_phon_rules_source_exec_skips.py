"""Issue #645 — missing source phonological rule reaches exec_skips."""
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
    def __init__(self, rules=()):
        self.PhonRules = _Ops(rules)


def test_phon_rules_missing_source_object_sinks_to_exec_skips(monkeypatch):
    monkeypatch.setattr(categories, "_guid_str_from",
                        lambda o: str(getattr(o, "guid", "")).lower())
    monkeypatch.setattr(categories, "_shared_unwrap", lambda o: o)

    src = _Proj([_Item("rule-other")])
    tgt = _Proj([])
    exec_skips = []
    ctx = RunContext(
        source_handle=src, source_project_name="S", source_project_path="/s",
        target_handle=tgt, target_project_name="T", target_project_path="/t",
        run_id="GT-20261223-135200", started_at="2026-12-23T13:52:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)
    missing_guid = "rule-missing"
    action = PlannedAction(
        category=GrammarCategory.PHONOLOGICAL_RULES,
        source_guid=missing_guid,
        intended_target_guid=missing_guid,
        summary="x",
    )

    result = categories.phonological_rules_execute_action(
        action, ctx, WSMapping(), None)

    assert isinstance(result, ActionOutcome)
    assert result.status == "skipped"
    assert result.recorded is True
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.PHONOLOGICAL_RULES
    assert sk.source_guid == missing_guid
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "not found in the source project" in sk.detail