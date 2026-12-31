"""Issue #975: compound late POS repair owner_kind when static ClassName is hidden."""

from __future__ import annotations

import sys
import types
from types import SimpleNamespace

import pytest

from gramtrans.Lib import categories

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


def test_late_pos_miss_records_concrete_msa_owner_kind(monkeypatch):
    pos = _Obj("pos-miss")
    s_msa = SimpleNamespace(guid="msa-1", PartOfSpeechRA=pos)
    t_msa = SimpleNamespace(guid="msa-1", PartOfSpeechRA=None)
    src_rule = SimpleNamespace(
        guid="rule-1",
        ClassName="MoEndoCompound",
        StratumRA=None,
        LeftMsaOA=s_msa,
    )
    tgt_rule = SimpleNamespace(guid="rule-1", StratumRA=None, LeftMsaOA=t_msa)

    monkeypatch.setattr(
        categories,
        "_rules_enumerate_all",
        lambda handle: [src_rule] if handle is source else [tgt_rule],
    )
    monkeypatch.setattr(
        categories,
        "_class_name_of",
        lambda obj: ("MoInflAffixMsa" if obj is s_msa
                     else "MoEndoCompound" if obj is src_rule else None),
    )
    monkeypatch.setattr(categories, "_cast_rule_concrete", lambda r: r)
    monkeypatch.setattr(categories, "_cast_to_concrete", lambda o: o)
    monkeypatch.setattr(
        categories,
        "_guid_str_from",
        lambda o: getattr(o, "guid", "") or "",
    )
    monkeypatch.setattr(categories, "_iter_pos", lambda _t: [])
    monkeypatch.setattr(categories, "_iter_all_pos", lambda _t: [])

    source = object()
    target = SimpleNamespace(Strata=SimpleNamespace(GetAll=lambda: []))
    dropped = []
    ctx = SimpleNamespace(source_handle=source, _exec_skips=[])
    categories._repair_template_and_rule_refs(ctx, target, None, dropped, [])

    assert len(dropped) == 1
    rec = dropped[0]
    assert rec.owner_kind == "MoInflAffixMsa"
    assert rec.owner_guid == "msa-1"
    assert rec.field_name == "PartOfSpeechRA"
    assert rec.item_guid == "pos-miss"