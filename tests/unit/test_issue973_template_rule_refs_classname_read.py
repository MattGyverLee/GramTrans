"""Issue #973: late compound ref repair when static ClassName is hidden."""

from __future__ import annotations

import sys
import types
from types import SimpleNamespace

import pytest

from gramtrans.Lib import categories
from gramtrans.Lib.models import GrammarCategory, SkipReason


@pytest.fixture(autouse=True)
def _stub_sil_lcm():
    fake_lcm = types.ModuleType("SIL.LCModel")
    fake_lcm.IMoInflAffixTemplate = lambda tpl: tpl
    sys.modules.setdefault("SIL", types.ModuleType("SIL"))
    original = sys.modules.get("SIL.LCModel")
    sys.modules["SIL.LCModel"] = fake_lcm
    try:
        yield
    finally:
        if original is None:
            sys.modules.pop("SIL.LCModel", None)
        else:
            sys.modules["SIL.LCModel"] = original


class _Obj:
    def __init__(self, guid):
        self.guid = guid
        self.Name = None


def test_late_compound_repair_runs_when_static_class_name_hidden(monkeypatch):
    st = _Obj("st-miss")
    src_rule = SimpleNamespace(guid="rule-1", StratumRA=st)
    tgt_rule = SimpleNamespace(guid="rule-1", StratumRA=None)

    monkeypatch.setattr(
        categories,
        "_rules_enumerate_all",
        lambda handle: [src_rule] if handle is source else [tgt_rule],
    )
    monkeypatch.setattr(
        categories,
        "_class_name_of",
        lambda obj: "MoEndoCompound" if obj is src_rule else None,
    )
    monkeypatch.setattr(categories, "_cast_rule_concrete", lambda r: r)
    monkeypatch.setattr(
        categories,
        "_guid_str_from",
        lambda o: "rule-1" if o in (src_rule, tgt_rule) else getattr(o, "guid", ""),
    )
    monkeypatch.setattr(categories, "_iter_pos", lambda _t: [])
    monkeypatch.setattr(
        categories,
        "_iter_all_pos",
        lambda _t: [],
    )

    source = object()
    target = SimpleNamespace(Strata=SimpleNamespace(GetAll=lambda: []))
    exec_skips = []
    ctx = SimpleNamespace(source_handle=source, _exec_skips=exec_skips)
    n = categories._repair_template_and_rule_refs(
        ctx, target, None, None, [])
    assert n == 0 and tgt_rule.StratumRA is None
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.ADHOC_COMPOUND_RULES
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert sk.source_guid == "rule-1"
    assert "st-miss" in sk.detail


def test_non_compound_rule_still_skipped(monkeypatch):
    src = SimpleNamespace(guid="r2", ClassName="MoMorphAdhocProhib")
    tgt = SimpleNamespace(guid="r2", ClassName="MoMorphAdhocProhib")
    set_ref_calls = []

    def fake_set_ref(*args, **kwargs):
        set_ref_calls.append(1)
        return 0

    monkeypatch.setattr(categories, "_set_ref_if_null", fake_set_ref)
    monkeypatch.setattr(
        categories, "_class_name_of", lambda obj: getattr(obj, "ClassName", None))
    monkeypatch.setattr(
        categories,
        "_rules_enumerate_all",
        lambda handle: [src] if handle is source else [tgt],
    )
    monkeypatch.setattr(
        categories,
        "_guid_str_from",
        lambda o: "r2" if o in (src, tgt) else getattr(o, "guid", ""),
    )
    monkeypatch.setattr(categories, "_iter_pos", lambda _t: [])

    source = object()
    target = SimpleNamespace(Strata=SimpleNamespace(GetAll=lambda: []))
    ctx = SimpleNamespace(source_handle=source, _exec_skips=[])
    categories._repair_template_and_rule_refs(ctx, target, None, None, [])
    assert set_ref_calls == []