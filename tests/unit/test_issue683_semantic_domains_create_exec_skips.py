"""Issue #683: semantic domain factory.Create failure reaches exec_skips."""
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


class _FakeSemanticDomain:
    def __init__(self, guid: str):
        self.guid = guid
        self.Guid = guid
        self.ClassName = "CmSemanticDomain"
        self.SubPossibilitiesOS = _FakeRefSeq()
        self.OwningFlid = 8008
        self.Owner = None


class _FailingFactory:
    def Create(self, _guid):
        raise RuntimeError("duplicate guid collision")


def test_semantic_domain_create_failure_sinks_to_exec_skips(monkeypatch):
    fake_lcm = types.ModuleType("SIL.LCModel")
    for n in ("ICmObject", "ICmPossibility", "ICmPossibilityList",
              "ICmSemanticDomainFactory"):
        setattr(fake_lcm, n, lambda raw: raw)
    fake_system = types.ModuleType("System")
    fake_system.Guid = type("G", (), {"Parse": staticmethod(lambda s: s)})
    sys.modules.setdefault("SIL", types.ModuleType("SIL"))
    monkeypatch.setitem(sys.modules, "SIL.LCModel", fake_lcm)
    monkeypatch.setitem(sys.modules, "System", fake_system)

    sd_guid = "sd-create-fail-683"
    src_sd = _FakeSemanticDomain(sd_guid)
    sd_list = _FakePossibilityList()
    sd_list.PossibilitiesOS.append(src_sd)
    cache = types.SimpleNamespace(
        LangProject=types.SimpleNamespace(SemanticDomainListOA=sd_list),
        DefaultAnalWs="en",
    )
    src = types.SimpleNamespace(Cache=cache)
    tgt_list = _FakePossibilityList()
    tgt_cache = types.SimpleNamespace(
        LangProject=types.SimpleNamespace(SemanticDomainListOA=tgt_list),
        DefaultAnalWs="en",
    )
    tgt = types.SimpleNamespace(
        Cache=tgt_cache,
        GetFactory=lambda _iface: _FailingFactory(),
    )

    monkeypatch.setattr(categories, "_guid_str_from",
                        lambda o: str(getattr(o, "guid", "")).lower())
    monkeypatch.setattr(
        categories, "_walk_semantic_domain_list",
        lambda _h, **_k: sd_list.PossibilitiesOS,
    )
    monkeypatch.setattr(categories, "_walk_possibilities",
                        lambda lst: list(lst.PossibilitiesOS))
    monkeypatch.setattr(categories, "_source_possibility_parent_guid",
                        lambda _o: None)
    monkeypatch.setattr(categories, "_copy_multistrings_ws_mapped",
                        lambda *a, **k: None)

    exec_skips = []
    ctx = RunContext(
        source_handle=src,
        source_project_name="S",
        source_project_path="/s",
        target_handle=tgt,
        target_project_name="T",
        target_project_path="/t",
        run_id="GT-683",
        started_at="2026-12-24T08:51:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)

    action = PlannedAction(
        category=GrammarCategory.SEMANTIC_DOMAINS,
        source_guid=sd_guid,
        intended_target_guid=sd_guid,
        summary="semantic domain",
    )

    outcome = categories.semantic_domains_execute_action(
        action, ctx, WSMapping(), None)

    assert isinstance(outcome, ActionOutcome)
    assert outcome.recorded is True
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category is GrammarCategory.SEMANTIC_DOMAINS
    assert skip.source_guid == sd_guid
    assert skip.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "ICmSemanticDomainFactory" in skip.detail
    assert "duplicate guid collision" in skip.detail
    assert len(tgt_list.PossibilitiesOS) == 0