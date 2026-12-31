"""Issue #969: late InputPOSesRC repair includes rules when static ClassName is hidden."""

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


def test_late_repair_runs_when_static_class_name_hidden(monkeypatch):
    from gramtrans.Lib import categories

    pos = _Obj("pos-miss")
    src_rhs = SimpleNamespace(guid="rhs-1", InputPOSesRC=[pos])
    # Live-shaped: no ClassName on the static wrapper.
    src_rule = SimpleNamespace(guid="rule-1", RightHandSidesOS=[src_rhs])
    tgt_rhs = SimpleNamespace(guid="rhs-1", InputPOSesRC=_Coll([]))
    tgt_rule = SimpleNamespace(
        guid="rule-1", ClassName="PhRegularRule", RightHandSidesOS=[tgt_rhs])

    monkeypatch.setattr(
        categories, "_class_name_of", lambda obj: "PhRegularRule" if obj is src_rule else getattr(obj, "ClassName", None))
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
    assert exec_skips[0].category is GrammarCategory.PHONOLOGICAL_RULES


def test_non_regular_rule_still_skipped(monkeypatch):
    from gramtrans.Lib import categories

    src_rule = SimpleNamespace(
        guid="rule-2", ClassName="PhMetathesisRule", RightHandSidesOS=[])
    monkeypatch.setattr(categories, "_class_name_of", lambda obj: getattr(obj, "ClassName", None))
    monkeypatch.setattr(categories, "_build_rule_rc_index", lambda *a, **k: {})
    resolves = []
    monkeypatch.setattr(
        categories,
        "_resolve_rule_rc_item",
        lambda *a, **k: resolves.append(1),
    )

    source = SimpleNamespace(PhonRules=SimpleNamespace(GetAll=lambda: [src_rule]))
    target = SimpleNamespace(
        Cache=SimpleNamespace(
            LangProject=SimpleNamespace(PhonologicalDataOA=object())),
        PhonRules=SimpleNamespace(GetAll=lambda: [SimpleNamespace(
            guid="rule-2", ClassName="PhMetathesisRule", RightHandSidesOS=[])]),
    )
    ctx = SimpleNamespace(source_handle=source, _exec_skips=[])
    categories._repair_rule_input_poses(ctx, target, None, None, [])
    assert resolves == []