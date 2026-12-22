"""Issue #564: MoAdhocProhibGr MembersOC child gaps reach exec_skips."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    PlannedAction,
    SkipReason,
    WSMapping,
)


class _FakeChild:
    def __init__(self, guid: str) -> None:
        self.guid = guid.lower()
        self.Guid = guid


class _FakeUnreadableChild:
    """MembersOC child whose Guid cannot be read via ICmObject."""


class _FakeGroupRule:
    def __init__(self, rule_guid: str, members: tuple) -> None:
        self.guid = rule_guid.lower()
        self.ClassName = "MoAdhocProhibGr"
        self.MembersOC = list(members)


class _FakeMembersOC:
    def __init__(self) -> None:
        self.add_log = []

    def Add(self, child):
        self.add_log.append(child)


def _run_group_execute(monkeypatch, *, dropped, ctx_overrides, rule_guid: str,
                       members: tuple, icm_side_effect=None):
    src_rule = _FakeGroupRule(rule_guid, members)
    new_rule = SimpleNamespace(MembersOC=_FakeMembersOC())

    monkeypatch.setattr(
        categories, "_rules_enumerate_all", lambda _src: iter([src_rule]))
    monkeypatch.setattr(
        categories, "_rule_subclass_info",
        lambda _r: ("MoAdhocProhibGr", object(), {}))
    monkeypatch.setattr(
        categories, "_create_with_guid",
        lambda *_a, **_k: (new_rule, False))
    monkeypatch.setattr(categories, "_copy_supplemental_scalars_ctx",
                        lambda *a, **k: None)
    monkeypatch.setattr(categories, "_wire_stratum", lambda *a, **k: None)
    monkeypatch.setattr(categories, "_find_target_obj_by_guid", lambda *_a: None)

    class _MorphRules:
        def GetSyncableProperties(self, _obj):
            return {}

        def ApplySyncableProperties(self, *_a, **_k):
            return None

    class _MorphData:
        AdhocCoProhibitionsOC = []

    class _Cache:
        DefaultAnalWs = 1
        LangProject = type("LP", (), {
            "MorphologicalDataOA": _MorphData(),
        })()

    source = type("S", (), {"MorphRules": _MorphRules()})()
    target = type("T", (), {"Cache": _Cache(), "MorphRules": _MorphRules()})()
    ctx = SimpleNamespace(
        source_handle=source,
        target_handle=target,
        _dropped=dropped,
        **ctx_overrides,
    )
    action = PlannedAction(
        category=GrammarCategory.ADHOC_COMPOUND_RULES,
        source_guid=rule_guid,
        intended_target_guid=rule_guid,
        summary="t",
    )

    lcm_mock = MagicMock()
    if icm_side_effect is not None:
        lcm_mock.ICmObject = icm_side_effect
    else:
        lcm_mock.ICmObject = lambda x: x
    with patch.dict("sys.modules", {"SIL": lcm_mock, "SIL.LCModel": lcm_mock}):
        categories.adhoc_compound_rules_execute_action(
            action, ctx, WSMapping(entries=()), "tag")
    return new_rule


def test_unreadable_group_child_guid_reaches_exec_skips(monkeypatch):
    exec_skips: list = []

    def _icm_raises(_obj):
        raise TypeError("Guid unavailable on group child proxy")

    new_rule = _run_group_execute(
        monkeypatch, dropped=None, ctx_overrides={"_exec_skips": exec_skips},
        rule_guid="group-1", members=(_FakeUnreadableChild(),),
        icm_side_effect=_icm_raises,
    )
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.ADHOC_COMPOUND_RULES
    assert skip.source_guid == "group-1"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "MembersOC" in skip.detail
    assert "Guid unavailable" in skip.detail
    assert new_rule.MembersOC.add_log == []


def test_unresolved_group_child_reaches_exec_skips(monkeypatch):
    exec_skips: list = []
    _run_group_execute(
        monkeypatch, dropped=None, ctx_overrides={"_exec_skips": exec_skips},
        rule_guid="group-2", members=(_FakeChild("child-missing"),))
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "child-missing" in skip.detail
    assert "not in target" in skip.detail


def test_unresolved_group_child_still_uses_dropped_list(monkeypatch):
    dropped: list = []
    _run_group_execute(
        monkeypatch, dropped=dropped, ctx_overrides={},
        rule_guid="group-3", members=(_FakeChild("child-x"),))
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "MembersOC"
    assert rec.item_guid == "child-x"