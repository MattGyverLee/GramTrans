"""Issue #420: MoAdhocProhibGr MembersOC re-parent drops reach exec_skips."""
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


class _FailMembersAdd:
    def __init__(self) -> None:
        self.add_calls = 0

    def Add(self, _child):
        self.add_calls += 1
        raise RuntimeError("re-parent rejected")


class _FakeChild:
    def __init__(self, guid: str) -> None:
        self.guid = guid.lower()
        self.Guid = guid


class _FakeGroupRule:
    def __init__(self, rule_guid: str, children: tuple[_FakeChild, ...]) -> None:
        self.guid = rule_guid.lower()
        self.ClassName = "MoAdhocProhibGr"
        self.MembersOC = list(children)


class _FakeNewGroup:
    def __init__(self) -> None:
        self.MembersOC = _FailMembersAdd()


def test_reparent_failure_reaches_exec_skips_when_dropped_none(monkeypatch):
    child = _FakeChild("child-1")
    src_rule = _FakeGroupRule("group-7", (child,))
    new_rule = _FakeNewGroup()

    monkeypatch.setattr(categories, "_guid_str_from",
                        lambda obj: getattr(obj, "guid", ""))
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
    monkeypatch.setattr(
        categories, "_find_target_obj_by_guid",
        lambda _coll, guid: child if guid == child.guid else None,
    )

    class _MorphRules:
        def GetSyncableProperties(self, _obj):
            return {}

        def ApplySyncableProperties(self, *_a, **_k):
            return None

    class _MorphData:
        AdhocCoProhibitionsOC = [child]

    class _Cache:
        DefaultAnalWs = 1
        LangProject = type("LP", (), {
            "MorphologicalDataOA": _MorphData(),
        })()

    target = type("T", (), {"Cache": _Cache(), "MorphRules": _MorphRules()})()
    ctx = SimpleNamespace(
        source_handle=type("S", (), {"MorphRules": _MorphRules()})(),
        target_handle=target,
        _exec_skips=[],
    )
    action = PlannedAction(
        category=GrammarCategory.ADHOC_COMPOUND_RULES,
        source_guid="group-7",
        intended_target_guid="group-7",
        summary="t",
    )

    lcm_mock = MagicMock()
    lcm_mock.ICmObject = lambda x: x
    with patch.dict("sys.modules", {"SIL": lcm_mock, "SIL.LCModel": lcm_mock}):
        categories.adhoc_compound_rules_execute_action(
            action, ctx, WSMapping(entries=()), "tag")

    assert new_rule.MembersOC.add_calls == 1
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category == GrammarCategory.ADHOC_COMPOUND_RULES
    assert skip.source_guid == "group-7"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "MembersOC" in skip.detail
    assert "re-parented" in skip.detail


def test_reparent_failure_still_uses_dropped_list(monkeypatch):
    child = _FakeChild("child-2")
    src_rule = _FakeGroupRule("group-8", (child,))
    new_rule = _FakeNewGroup()
    dropped = []

    monkeypatch.setattr(categories, "_guid_str_from",
                        lambda obj: getattr(obj, "guid", ""))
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
    monkeypatch.setattr(
        categories, "_find_target_obj_by_guid",
        lambda _coll, guid: child if guid == child.guid else None,
    )

    class _MorphRules:
        def GetSyncableProperties(self, _obj):
            return {}

        def ApplySyncableProperties(self, *_a, **_k):
            return None

    class _MorphData:
        AdhocCoProhibitionsOC = [child]

    class _Cache:
        DefaultAnalWs = 1
        LangProject = type("LP", (), {
            "MorphologicalDataOA": _MorphData(),
        })()

    target = type("T", (), {"Cache": _Cache(), "MorphRules": _MorphRules()})()
    ctx = SimpleNamespace(
        source_handle=type("S", (), {"MorphRules": _MorphRules()})(),
        target_handle=target,
        _dropped=dropped,
    )
    action = PlannedAction(
        category=GrammarCategory.ADHOC_COMPOUND_RULES,
        source_guid="group-8",
        intended_target_guid="group-8",
        summary="t",
    )

    lcm_mock = MagicMock()
    lcm_mock.ICmObject = lambda x: x
    with patch.dict("sys.modules", {"SIL": lcm_mock, "SIL.LCModel": lcm_mock}):
        categories.adhoc_compound_rules_execute_action(
            action, ctx, WSMapping(entries=()), "tag")

    assert len(dropped) == 1
    assert isinstance(dropped[0], DroppedItemRecord)
    assert dropped[0].field_name == "MembersOC"
    assert dropped[0].item_guid == "child-2"