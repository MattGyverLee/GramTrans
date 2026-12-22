"""Issue #589: affix_templates_execute_action Carrier B reaches exec_skips."""
from __future__ import annotations

import sys
import types
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    PlannedAction,
    RunContext,
    SkipReason,
    WSMapping,
)


class _FakeTemplate:
    def __init__(self, guid: str) -> None:
        self.guid = guid.lower()


class _FakePos:
    def __init__(self, pos_guid: str, tpl: _FakeTemplate) -> None:
        self.guid = pos_guid.lower()
        self.AffixTemplatesOS = [tpl]
        self.AffixSlotsOC = []


def _run_carrier_failure(monkeypatch, *, dropped, exec_skips, tpl_guid: str,
                         carrier_side_effect):
    src_tpl = _FakeTemplate(tpl_guid)
    pos_guid = "owner-pos-589"
    src_pos = _FakePos(pos_guid, src_tpl)
    target_pos = SimpleNamespace(AffixTemplatesOS=SimpleNamespace(Add=lambda _o: None))

    monkeypatch.setattr(categories, "_iter_pos", lambda _h: [src_pos])
    monkeypatch.setattr(categories, "_as_pos", lambda p: p)
    monkeypatch.setattr(
        categories, "_guid_str_from",
        lambda obj: getattr(obj, "guid", "") or "",
    )
    monkeypatch.setattr(
        categories, "_resolve_target_pos",
        lambda *a, **k: target_pos,
    )
    monkeypatch.setattr(categories, "_safe_add_to_owner", lambda *a, **k: None)
    monkeypatch.setattr(categories, "_wire_stratum", lambda *a, **k: None)
    monkeypatch.setattr(categories, "_run_tail_once", lambda *a, **k: None)

    class _MorphRules:
        def GetSyncableProperties(self, _obj):
            return {}

        def ApplySyncableProperties(self, *_a, **_k):
            return None

    class _Cache:
        DefaultAnalWs = 1

    source = type("S", (), {"MorphRules": _MorphRules()})()
    factory_obj = type("F", (), {"Create": staticmethod(lambda _g: new_tpl)})()

    class _Target:
        Cache = _Cache()
        MorphRules = _MorphRules()

        @staticmethod
        def GetFactory(_iface):
            return factory_obj

    target = _Target()
    ctx = RunContext(
        source_handle=source,
        source_project_name="S",
        source_project_path="/s",
        target_handle=target,
        target_project_name="T",
        target_project_path="/t",
        run_id="GT-test",
        started_at="2026-12-22T00:00:00",
    )
    if dropped is not None:
        object.__setattr__(ctx, "_dropped", dropped)
    if exec_skips is not None:
        object.__setattr__(ctx, "_exec_skips", exec_skips)

    new_tpl = object()

    lcm = types.ModuleType("SIL.LCModel")

    lcm.IMoInflAffixTemplateFactory = lambda raw: raw
    lcm.IMoInflAffixTemplate = lambda o: o
    lcm.ICmObject = lambda o: o
    sysmod = types.ModuleType("System")
    sysmod.Guid = type("G", (), {"Parse": staticmethod(lambda s: s)})

    monkeypatch.setattr(
        "gramtrans.Lib.residue.apply_carrier_b",
        MagicMock(side_effect=carrier_side_effect),
    )

    action = PlannedAction(
        category=GrammarCategory.AFFIX_TEMPLATES,
        source_guid=tpl_guid,
        intended_target_guid=tpl_guid,
        summary="t",
    )
    with patch.dict("sys.modules", {"SIL": types.ModuleType("SIL"),
                                    "SIL.LCModel": lcm,
                                    "System": sysmod}):
        categories.affix_templates_execute_action(
            action, ctx, WSMapping(entries=()), "tag")


def test_affix_template_carrier_b_reaches_exec_skips_when_dropped_none(monkeypatch):
    exec_skips: list = []
    tpl_guid = "tpl-carrier-589a"
    _run_carrier_failure(
        monkeypatch,
        dropped=None,
        exec_skips=exec_skips,
        tpl_guid=tpl_guid,
        carrier_side_effect=RuntimeError("stamp failed"),
    )
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.AFFIX_TEMPLATES
    assert skip.source_guid == tpl_guid
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "ImportResidue" in skip.detail
    assert "Carrier B" in skip.detail


def test_affix_template_carrier_b_still_uses_dropped_list(monkeypatch):
    dropped: list = []
    tpl_guid = "tpl-carrier-589b"
    _run_carrier_failure(
        monkeypatch,
        dropped=dropped,
        exec_skips=None,
        tpl_guid=tpl_guid,
        carrier_side_effect=ValueError("no description write"),
    )
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "ImportResidue"
    assert rec.owner_kind == "MoInflAffixTemplate"
    assert "Carrier B" in rec.reason