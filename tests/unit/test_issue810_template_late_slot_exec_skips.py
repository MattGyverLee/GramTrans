"""Issue #810: late template slot repair reaches exec_skips when dropped is None."""

from __future__ import annotations

import sys
import types

from types import SimpleNamespace

import pytest

from gramtrans.Lib import categories
from gramtrans.Lib.models import GrammarCategory, SkipReason


class _Obj:
    def __init__(self, guid):
        self.guid = guid
        self.Name = None


class _Seq(list):
    def Insert(self, i, x):
        self.insert(i, x)


@pytest.fixture
def _fake_lcm(monkeypatch):
    lcm = types.ModuleType("SIL.LCModel")
    lcm.IMoInflAffixTemplate = lambda o: o
    sys.modules.setdefault("SIL", types.ModuleType("SIL"))
    monkeypatch.setitem(sys.modules, "SIL.LCModel", lcm)


def _template(*, guid: str, suffix_slots=()):
    return SimpleNamespace(
        guid=guid,
        PrefixSlotsRS=_Seq(),
        SuffixSlotsRS=_Seq(suffix_slots),
        EncliticSlotsRS=_Seq(),
        ProcliticSlotsRS=_Seq(),
        SlotsRS=_Seq(),
    )


def test_absent_slot_sinks_to_exec_skips_when_dropped_unwired(_fake_lcm):
    s1, s2 = _Obj("s1"), _Obj("s2")
    src = _template(guid="tpl-1", suffix_slots=[s1, s2])
    tgt = _template(guid="tpl-1", suffix_slots=[s1])
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    n = categories._repair_template_slot_seqs(
        src, tgt, {"s1": s1}, None, [], context=ctx)
    assert n == 0
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.AFFIX_TEMPLATES
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert sk.source_guid == "tpl-1"
    assert "s2" in sk.detail
    assert "slot absent from target" in sk.detail


def test_absent_slot_appends_dropped_when_collector_wired(_fake_lcm):
    s1, s2 = _Obj("s1"), _Obj("s2")
    src = _template(guid="tpl-1", suffix_slots=[s1, s2])
    tgt = _template(guid="tpl-1", suffix_slots=[s1])
    dropped = []
    n = categories._repair_template_slot_seqs(
        src, tgt, {"s1": s1}, dropped, [])
    assert n == 0
    assert len(dropped) == 1
    assert dropped[0].field_name == "SuffixSlotsRS"
    assert dropped[0].item_guid == "s2"