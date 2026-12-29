"""Issue #605: semantic_domains_execute_action Carrier B reaches exec_skips."""
from __future__ import annotations

import sys
import types
from types import SimpleNamespace
from unittest.mock import MagicMock

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    PlannedAction,
    SkipReason,
    WSMapping,
)


class _FakeSemanticDomain:
    def __init__(self, guid: str) -> None:
        self.guid = guid.lower()


def _run_carrier_failure(monkeypatch, *, dropped, exec_skips, sd_guid: str,
                         carrier_side_effect):
    src_obj = _FakeSemanticDomain(sd_guid)
    new_sd = SimpleNamespace()

    monkeypatch.setattr(
        categories, "_walk_semantic_domain_list",
        lambda _src, **_k: iter([src_obj]),
    )
    monkeypatch.setattr(
        categories, "_guid_str_from",
        lambda obj: getattr(obj, "guid", "") or "",
    )
    monkeypatch.setattr(
        categories, "_source_possibility_parent_guid",
        lambda _obj: None,
    )
    factory = SimpleNamespace(Create=lambda _g: new_sd)
    monkeypatch.setattr(
        categories, "_safe_add_to_owner",
        lambda *a, **k: None,
    )
    monkeypatch.setattr(
        categories, "_copy_multistrings_ws_mapped",
        lambda *a, **k: None,
    )

    fake_lcm = types.ModuleType("SIL.LCModel")
    fake_lcm.ICmSemanticDomainFactory = type("F", (), {})
    for name in ("ICmObject", "ICmPossibility", "ICmPossibilityList"):
        setattr(fake_lcm, name, lambda x: x)
    fake_system = types.ModuleType("System")
    fake_system.Guid = type("G", (), {"Parse": staticmethod(lambda s: s)})
    monkeypatch.setitem(sys.modules, "SIL", types.ModuleType("SIL"))
    monkeypatch.setitem(sys.modules, "SIL.LCModel", fake_lcm)
    monkeypatch.setitem(sys.modules, "System", fake_system)

    domain_list = SimpleNamespace(PossibilitiesOS=SimpleNamespace())
    lang_project = SimpleNamespace(SemanticDomainListOA=domain_list)
    cache = SimpleNamespace(DefaultAnalWs=1, LangProject=lang_project)
    target = SimpleNamespace(
        Cache=cache,
        GetFactory=lambda _cls: factory,
    )
    source = object()
    ctx = SimpleNamespace(
        source_handle=source,
        target_handle=target,
        _dropped=dropped,
        _exec_skips=exec_skips,
    )
    monkeypatch.setattr(
        "gramtrans.Lib.residue.apply_carrier_b",
        MagicMock(side_effect=carrier_side_effect),
    )
    action = PlannedAction(
        category=GrammarCategory.SEMANTIC_DOMAINS,
        source_guid=sd_guid,
        intended_target_guid=sd_guid,
        summary="t",
    )
    categories.semantic_domains_execute_action(
        action, ctx, WSMapping(entries=()), "tag")


def test_semantic_domain_carrier_b_reaches_exec_skips_when_dropped_none(
        monkeypatch):
    exec_skips: list = []
    sd_guid = "semantic-carrier-605a"
    _run_carrier_failure(
        monkeypatch,
        dropped=None,
        exec_skips=exec_skips,
        sd_guid=sd_guid,
        carrier_side_effect=RuntimeError("stamp failed"),
    )
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.SEMANTIC_DOMAINS
    assert skip.source_guid == sd_guid
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "ImportResidue" in skip.detail
    assert "stamp failed" in skip.detail


def test_semantic_domain_carrier_b_reaches_dropped_when_wired(monkeypatch):
    dropped: list[DroppedItemRecord] = []
    exec_skips: list = []
    sd_guid = "semantic-carrier-605b"
    _run_carrier_failure(
        monkeypatch,
        dropped=dropped,
        exec_skips=exec_skips,
        sd_guid=sd_guid,
        carrier_side_effect=ValueError("no desc"),
    )
    assert len(dropped) == 1
    rec = dropped[0]
    assert rec.owner_kind == "ICmSemanticDomainFactory"
    assert rec.field_name == "ImportResidue"
    assert rec.owner_guid == sd_guid
    assert "no desc" in rec.reason
    assert exec_skips == []