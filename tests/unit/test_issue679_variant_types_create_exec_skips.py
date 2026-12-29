"""Issue #679: variant type factory.Create failure reaches exec_skips."""
from __future__ import annotations

import sys
import types

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    ActionOutcome,
    GrammarCategory,
    PlannedAction,
    RunContext,
    SkipReason,
    WSMapping,
)


class _FakeRefSeq(list):
    def Add(self, o):
        self.append(o)


class _FakePossibilityList:
    def __init__(self):
        self.PossibilitiesOS = _FakeRefSeq()


class _FakePossibility:
    def __init__(self, guid: str, class_name: str = "LexEntryType"):
        self.guid = guid
        self.Guid = guid
        self.ClassName = class_name
        self.SubPossibilitiesOS = _FakeRefSeq()
        self.OwningFlid = 8008
        self.Owner = None


class _FailingFactory:
    def Create(self, _guid):
        raise RuntimeError("duplicate guid collision")


def test_variant_type_create_failure_sinks_to_exec_skips(monkeypatch):
    fake_lcm = types.ModuleType("SIL.LCModel")
    for n in ("ICmObject", "ICmPossibility", "ICmPossibilityList",
              "ILexEntryInflTypeFactory", "ILexEntryTypeFactory"):
        setattr(fake_lcm, n, lambda raw: raw)
    fake_system = types.ModuleType("System")
    fake_system.Guid = type("G", (), {"Parse": staticmethod(lambda s: s)})
    sys.modules.setdefault("SIL", types.ModuleType("SIL"))
    monkeypatch.setitem(sys.modules, "SIL.LCModel", fake_lcm)
    monkeypatch.setitem(sys.modules, "System", fake_system)

    vt_guid = "vt-create-fail-679"
    src_vt = _FakePossibility(vt_guid)
    variant_list = _FakePossibilityList()
    variant_list.PossibilitiesOS.append(src_vt)
    lexdb = types.SimpleNamespace(
        VariantEntryTypesOA=variant_list,
    )
    cache = types.SimpleNamespace(
        LangProject=types.SimpleNamespace(LexDbOA=lexdb),
        DefaultAnalWs="en",
    )
    src = types.SimpleNamespace(Cache=cache)
    tgt_list = _FakePossibilityList()
    tgt_lexdb = types.SimpleNamespace(VariantEntryTypesOA=tgt_list)
    tgt_cache = types.SimpleNamespace(
        LangProject=types.SimpleNamespace(LexDbOA=tgt_lexdb),
        DefaultAnalWs="en",
    )
    tgt = types.SimpleNamespace(Cache=tgt_cache)

    monkeypatch.setattr(categories, "_guid_str_from",
                        lambda o: str(getattr(o, "guid", "")).lower())
    monkeypatch.setattr(
        categories, "_walk_possibilities_via_lexdb",
        lambda _h, _attr, **_k: variant_list.PossibilitiesOS,
    )
    monkeypatch.setattr(categories, "_walk_possibilities",
                        lambda lst: list(lst.PossibilitiesOS))
    monkeypatch.setattr(
        categories, "_entry_type_factory_for_source",
        lambda _src, _tgt, **_k: (_FailingFactory(), "ILexEntryTypeFactory"),
    )
    monkeypatch.setattr(categories, "_source_possibility_parent_guid",
                        lambda _o: None)
    monkeypatch.setattr(categories, "_copy_multistrings_ws_mapped",
                        lambda *a, **k: None)
    monkeypatch.setattr(categories, "_copy_infl_type_glosses",
                        lambda *a, **k: None)

    exec_skips = []
    ctx = RunContext(
        source_handle=src,
        source_project_name="S",
        source_project_path="/s",
        target_handle=tgt,
        target_project_name="T",
        target_project_path="/t",
        run_id="GT-679",
        started_at="2026-12-24T06:53:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)

    action = PlannedAction(
        category=GrammarCategory.VARIANT_TYPES,
        source_guid=vt_guid,
        intended_target_guid=vt_guid,
        summary="variant",
    )

    outcome = categories.variant_types_execute_action(
        action, ctx, WSMapping(), None)

    assert isinstance(outcome, ActionOutcome)
    assert outcome.recorded is True
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category is GrammarCategory.VARIANT_TYPES
    assert skip.source_guid == vt_guid
    assert skip.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "ILexEntryTypeFactory" in skip.detail
    assert "duplicate guid collision" in skip.detail
    assert len(tgt_list.PossibilitiesOS) == 0