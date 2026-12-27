"""Issue #821: late InputPOSesRC repair read-backs Add (silent no-op)."""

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


class _Obj:
    def __init__(self, guid):
        self.guid = guid
        self.Guid = guid


class _Coll(list):
    def Add(self, item):
        self.append(item)


class _NoOpAddColl(list):
    def Add(self, item):
        pass


def test_late_input_poses_noop_add_reports_exec_skips(monkeypatch):
    from gramtrans.Lib import categories

    pos = _Obj("pos-1")
    target_pos = _Obj("pos-1")

    monkeypatch.setattr(
        categories, "_resolve_rule_rc_item",
        lambda *_a, **_k: target_pos)
    monkeypatch.setattr(
        categories, "_build_rule_rc_index", lambda *a, **k: {})

    src_rhs = SimpleNamespace(
        guid="rhs-1", InputPOSesRC=[pos])
    tgt_rhs = SimpleNamespace(
        guid="rhs-1", InputPOSesRC=_NoOpAddColl())
    src_rule = SimpleNamespace(
        guid="rule-1", ClassName="PhRegularRule",
        RightHandSidesOS=[src_rhs])
    tgt_rule = SimpleNamespace(
        guid="rule-1", ClassName="PhRegularRule",
        RightHandSidesOS=[tgt_rhs])

    source = SimpleNamespace(
        PhonRules=SimpleNamespace(GetAll=lambda: [src_rule]))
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
    assert "InputPOSesRC" in sk.detail
    assert "pos-1" in sk.detail
    assert list(tgt_rhs.InputPOSesRC) == []


def test_late_input_poses_successful_add_counts_write(monkeypatch):
    from gramtrans.Lib import categories

    pos = _Obj("pos-1")
    target_pos = _Obj("pos-1")

    monkeypatch.setattr(
        categories, "_resolve_rule_rc_item",
        lambda *_a, **_k: target_pos)
    monkeypatch.setattr(
        categories, "_build_rule_rc_index", lambda *a, **k: {})

    src_rhs = SimpleNamespace(
        guid="rhs-1", InputPOSesRC=[pos])
    tgt_coll = _Coll()
    tgt_rhs = SimpleNamespace(
        guid="rhs-1", InputPOSesRC=tgt_coll)
    src_rule = SimpleNamespace(
        guid="rule-1", ClassName="PhRegularRule",
        RightHandSidesOS=[src_rhs])
    tgt_rule = SimpleNamespace(
        guid="rule-1", ClassName="PhRegularRule",
        RightHandSidesOS=[tgt_rhs])

    source = SimpleNamespace(
        PhonRules=SimpleNamespace(GetAll=lambda: [src_rule]))
    target = SimpleNamespace(
        Cache=SimpleNamespace(
            LangProject=SimpleNamespace(PhonologicalDataOA=object())),
        PhonRules=SimpleNamespace(GetAll=lambda: [tgt_rule]),
    )
    ctx = SimpleNamespace(source_handle=source)
    n = categories._repair_rule_input_poses(ctx, target, None, None, [])
    assert n == 1
    assert list(tgt_coll) == [target_pos]