"""Issue #595: MorphRules sync failure in affix_templates reaches exec_skips."""
from __future__ import annotations

import sys
import types
from types import SimpleNamespace
from unittest.mock import patch

from gramtrans.Lib import categories
from gramtrans.Lib import residue as residue_mod
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    PlannedAction,
    SkipReason,
    WSMapping,
)


def _fake_lcm_modules():
    lcm = types.ModuleType("SIL.LCModel")
    for n in (
        "IMoInflAffixTemplateFactory", "IMoInflAffixTemplate", "ICmObject",
    ):
        setattr(lcm, n, lambda o: o)
    sysmod = types.ModuleType("System")
    sysmod.Guid = type("G", (), {"Parse": staticmethod(lambda s: s)})
    return {"SIL": types.ModuleType("SIL"), "SIL.LCModel": lcm, "System": sysmod}


class _MorphRulesFail:
    def GetSyncableProperties(self, _obj):
        raise AttributeError("MorphRules surface missing on test double")

    def ApplySyncableProperties(self, *_a, **_k):
        return None


class _Cache:
    DefaultAnalWs = "ws"


def _run_execute(monkeypatch, *, dropped, ctx_overrides, template_guid: str):
    class _Tpl:
        Guid = template_guid

    class _Pos:
        AffixTemplatesOS = [_Tpl()]

    target_pos = SimpleNamespace(AffixSlotsOC=[], AffixTemplatesOS=SimpleNamespace())

    monkeypatch.setattr(categories, "_iter_pos", lambda h: [_Pos()])
    monkeypatch.setattr(categories, "_as_pos", lambda p: p)
    monkeypatch.setattr(
        categories, "_guid_str_from",
        lambda o: getattr(o, "Guid", "pos-guid"))
    monkeypatch.setattr(
        categories, "_resolve_target_pos", lambda *a, **k: target_pos)
    monkeypatch.setattr(categories, "_safe_add_to_owner", lambda *a, **k: None)
    monkeypatch.setattr(categories, "_wire_stratum", lambda *a, **k: None)
    monkeypatch.setattr(categories, "_run_tail_once", lambda *a, **k: None)
    monkeypatch.setattr(residue_mod, "apply_carrier_b", lambda *a, **k: None)

    new_tpl = object()
    class _Factory:
        def Create(self, _guid):
            return new_tpl

    class _Target:
        Cache = _Cache()

        def GetFactory(self, _iface):
            return _Factory()

    source = type("S", (), {"MorphRules": _MorphRulesFail()})()
    target = _Target()
    target.MorphRules = _MorphRulesFail()
    ctx = SimpleNamespace(
        source_handle=source,
        target_handle=target,
        _dropped=dropped,
        **ctx_overrides,
    )
    action = PlannedAction(
        category=GrammarCategory.AFFIX_TEMPLATES,
        source_guid=template_guid,
        intended_target_guid=template_guid,
        summary="t",
    )
    with patch.dict(sys.modules, _fake_lcm_modules()):
        categories.affix_templates_execute_action(
            action, ctx, WSMapping(entries=()), "tag")


def test_morphrules_sync_failure_reaches_exec_skips_when_dropped_none(monkeypatch):
    ctx_overrides = {"_exec_skips": []}
    _run_execute(
        monkeypatch, dropped=None, ctx_overrides=ctx_overrides,
        template_guid="tmpl-sync-1",
    )
    exec_skips = ctx_overrides["_exec_skips"]
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.AFFIX_TEMPLATES
    assert skip.source_guid == "tmpl-sync-1"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "SyncableProperties" in skip.detail
    assert "MorphRules surface missing" in skip.detail


def test_morphrules_sync_failure_still_uses_dropped_list(monkeypatch):
    dropped: list = []
    _run_execute(
        monkeypatch, dropped=dropped, ctx_overrides={},
        template_guid="tmpl-sync-2",
    )
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "SyncableProperties"
    assert rec.owner_kind == "MoInflAffixTemplate"
    assert "MorphRules sync failed" in rec.reason