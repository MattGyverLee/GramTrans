"""Issue #814: late StratumRA/POS set_ref_if_null reaches exec_skips when dropped is None."""

from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import categories
from gramtrans.Lib.models import GrammarCategory, SkipReason


class _Obj:
    def __init__(self, guid):
        self.guid = guid
        self.Name = None


def test_absent_stratum_sinks_to_exec_skips_for_template():
    st = _Obj("st-miss")
    src = SimpleNamespace(StratumRA=st)
    tgt = SimpleNamespace(StratumRA=None)
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    n = categories._set_ref_if_null(
        src, tgt, "StratumRA", {},
        dropped=None, context=ctx,
        category=GrammarCategory.AFFIX_TEMPLATES,
        owner_kind="MoInflAffixTemplate", owner_guid="tpl-1")
    assert n == 0 and tgt.StratumRA is None
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.AFFIX_TEMPLATES
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert sk.source_guid == "tpl-1"
    assert "st-miss" in sk.detail


def test_absent_stratum_sinks_to_exec_skips_for_compound():
    st = _Obj("st-miss")
    src = SimpleNamespace(StratumRA=st)
    tgt = SimpleNamespace(StratumRA=None)
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    n = categories._set_ref_if_null(
        src, tgt, "StratumRA", {},
        dropped=None, context=ctx,
        category=GrammarCategory.ADHOC_COMPOUND_RULES,
        owner_kind="MoEndoCompound", owner_guid="rule-1")
    assert n == 0
    assert len(exec_skips) == 1
    assert exec_skips[0].category is GrammarCategory.ADHOC_COMPOUND_RULES
    assert "st-miss" in exec_skips[0].detail


def test_absent_pos_appends_dropped_when_collector_wired():
    pos = _Obj("pos-miss")
    src = SimpleNamespace(PartOfSpeechRA=pos)
    tgt = SimpleNamespace(PartOfSpeechRA=None)
    dropped = []
    n = categories._set_ref_if_null(
        src, tgt, "PartOfSpeechRA", {},
        dropped=dropped, context=None,
        category=GrammarCategory.ADHOC_COMPOUND_RULES,
        owner_kind="MoInflAffixMsa", owner_guid="msa-1")
    assert n == 0
    assert len(dropped) == 1
    assert dropped[0].field_name == "PartOfSpeechRA"
    assert dropped[0].item_guid == "pos-miss"