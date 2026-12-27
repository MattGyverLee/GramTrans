"""Issue #819: late Req/ExclRuleFeatsRC repair reaches exec_skips when dropped is None."""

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


def _run_repair(monkeypatch, *, rc_attr, src_items, tgt_coll, resolve):
    from gramtrans.Lib import categories

    monkeypatch.setattr(categories, "_resolve_rule_rc_item", resolve)
    monkeypatch.setattr(categories, "_build_rule_rc_index", lambda *a, **k: {})

    src_rhs = SimpleNamespace(
        guid="rhs-1",
        InputPOSesRC=[] if rc_attr != "InputPOSesRC" else list(src_items),
        ReqRuleFeatsRC=[] if rc_attr != "ReqRuleFeatsRC" else list(src_items),
        ExclRuleFeatsRC=[] if rc_attr != "ExclRuleFeatsRC" else list(src_items),
    )
    tgt_rhs = SimpleNamespace(
        guid="rhs-1",
        InputPOSesRC=_Coll() if rc_attr != "InputPOSesRC" else tgt_coll,
        ReqRuleFeatsRC=_Coll() if rc_attr != "ReqRuleFeatsRC" else tgt_coll,
        ExclRuleFeatsRC=_Coll() if rc_attr != "ExclRuleFeatsRC" else tgt_coll,
    )
    src_rule = SimpleNamespace(
        guid="rule-1", ClassName="PhRegularRule", RightHandSidesOS=[src_rhs])
    tgt_rule = SimpleNamespace(
        guid="rule-1", ClassName="PhRegularRule", RightHandSidesOS=[tgt_rhs])

    source = SimpleNamespace(PhonRules=SimpleNamespace(GetAll=lambda: [src_rule]))
    target = SimpleNamespace(
        Cache=SimpleNamespace(
            LangProject=SimpleNamespace(PhonologicalDataOA=object())),
        PhonRules=SimpleNamespace(GetAll=lambda: [tgt_rule]),
    )
    exec_skips = []
    ctx = SimpleNamespace(source_handle=source, _exec_skips=exec_skips)
    n = categories._repair_rule_input_poses(ctx, target, None, None, [])
    return n, exec_skips, tgt_coll


def test_unresolved_req_rule_feats_sinks_to_exec_skips(monkeypatch):
    feat = _Obj("feat-miss")
    n, exec_skips, _ = _run_repair(
        monkeypatch, rc_attr="ReqRuleFeatsRC", src_items=[feat],
        tgt_coll=_Coll([]), resolve=lambda *a, **k: None)
    assert n == 0
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.PHONOLOGICAL_RULES
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert sk.source_guid == "rule-1"
    assert "ReqRuleFeatsRC" in sk.detail
    assert "feat-miss" in sk.detail


def test_unresolved_excl_rule_feats_sinks_to_exec_skips(monkeypatch):
    feat = _Obj("excl-miss")
    n, exec_skips, _ = _run_repair(
        monkeypatch, rc_attr="ExclRuleFeatsRC", src_items=[feat],
        tgt_coll=_Coll([]), resolve=lambda *a, **k: None)
    assert n == 0
    assert len(exec_skips) == 1
    assert "ExclRuleFeatsRC" in exec_skips[0].detail
    assert "excl-miss" in exec_skips[0].detail


def test_resolved_req_rule_feat_is_added_late(monkeypatch):
    feat = _Obj("feat-ok")
    tgt_coll = _Coll([])
    target_feat = _Obj("feat-ok")

    def _resolve(_ctx, attr, _src, _idx):
        return target_feat if attr == "ReqRuleFeatsRC" else None

    n, exec_skips, tgt_coll = _run_repair(
        monkeypatch, rc_attr="ReqRuleFeatsRC", src_items=[feat],
        tgt_coll=tgt_coll, resolve=_resolve)
    assert n == 1
    assert exec_skips == []
    assert list(tgt_coll) == [target_feat]