"""Issue #816: late InputPOSesRC repair reaches exec_skips when dropped is None."""

from __future__ import annotations

import sys
import types
from types import SimpleNamespace

import pytest

from gramtrans.Lib.models import GrammarCategory, SkipReason


@pytest.fixture(autouse=True)
def _fake_lcm(monkeypatch):
    fake_lcm = types.ModuleType("SIL.LCModel")
    fake_lcm.IPhRegularRule = lambda x: x
    sil = types.ModuleType("SIL")
    sil.LCModel = fake_lcm
    monkeypatch.setitem(sys.modules, "SIL", sil)
    monkeypatch.setitem(sys.modules, "SIL.LCModel", fake_lcm)


class _Coll:
    def __init__(self, items=()):
        self._items = list(items)

    def __iter__(self):
        return iter(self._items)

    def Add(self, item):
        self._items.append(item)


class _Obj:
    def __init__(self, guid):
        self.guid = guid
        self.Guid = guid


def test_unresolved_input_pos_sinks_to_exec_skips(monkeypatch):
    from gramtrans.Lib import categories

    pos = _Obj("pos-miss")
    src_rhs = SimpleNamespace(guid="rhs-1", InputPOSesRC=[pos])
    src_rule = SimpleNamespace(
        guid="rule-1", ClassName="PhRegularRule", RightHandSidesOS=[src_rhs])
    tgt_rhs = SimpleNamespace(guid="rhs-1", InputPOSesRC=_Coll([]))
    tgt_rule = SimpleNamespace(
        guid="rule-1", ClassName="PhRegularRule", RightHandSidesOS=[tgt_rhs])

    monkeypatch.setattr(categories, "_resolve_rule_rc_item", lambda *a, **k: None)
    monkeypatch.setattr(categories, "_build_rule_rc_index", lambda *a, **k: {})

    source = SimpleNamespace(PhonRules=SimpleNamespace(GetAll=lambda: [src_rule]))
    target = SimpleNamespace(
        Cache=SimpleNamespace(
            LangProject=SimpleNamespace(PhonologicalDataOA=object())),
        PhonRules=SimpleNamespace(GetAll=lambda: [tgt_rule]),
    )
    exec_skips = []
    ctx = SimpleNamespace(source_handle=source, _exec_skips=exec_skips)
    n = categories._repair_rule_input_poses(ctx, target, None, None, [])
    assert n == 0
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.PHONOLOGICAL_RULES
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert sk.source_guid == "rule-1"
    assert "InputPOSesRC" in sk.detail
    assert "pos-miss" in sk.detail


def test_unresolved_input_pos_appends_dropped_when_collector_wired(monkeypatch):
    from gramtrans.Lib import categories

    pos = _Obj("pos-miss")
    src_rhs = SimpleNamespace(guid="rhs-1", InputPOSesRC=[pos])
    src_rule = SimpleNamespace(
        guid="rule-1", ClassName="PhRegularRule", RightHandSidesOS=[src_rhs])
    tgt_rhs = SimpleNamespace(guid="rhs-1", InputPOSesRC=_Coll([]))
    tgt_rule = SimpleNamespace(
        guid="rule-1", ClassName="PhRegularRule", RightHandSidesOS=[tgt_rhs])

    monkeypatch.setattr(categories, "_resolve_rule_rc_item", lambda *a, **k: None)
    monkeypatch.setattr(categories, "_build_rule_rc_index", lambda *a, **k: {})

    source = SimpleNamespace(PhonRules=SimpleNamespace(GetAll=lambda: [src_rule]))
    target = SimpleNamespace(
        Cache=SimpleNamespace(
            LangProject=SimpleNamespace(PhonologicalDataOA=object())),
        PhonRules=SimpleNamespace(GetAll=lambda: [tgt_rule]),
    )
    dropped = []
    # Collector path; wired exec_skips wins (#727/#733 precedence, train #818).
    ctx = SimpleNamespace(source_handle=source, _exec_skips=None)
    n = categories._repair_rule_input_poses(ctx, target, None, dropped, [])
    assert n == 0
    assert len(dropped) == 1
    assert dropped[0].field_name == "InputPOSesRC"
    assert dropped[0].item_guid == "pos-miss"