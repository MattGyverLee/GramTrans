"""Issue #713: sense sync failures reach exec_skips without _dropped."""
from __future__ import annotations

import sys
import types
from types import SimpleNamespace

import pytest

from gramtrans.Lib import categories, owned
from gramtrans.Lib.models import GrammarCategory, SkipReason


class _RefusingSenseOps:
    def GetSyncableProperties(self, _src):
        return {}

    def ApplySyncableProperties(self, *_a, **kw):
        raise TypeError("sync refused")


class _Ops:
    def GetSyncableProperties(self, _obj):
        return {}

    def ApplySyncableProperties(self, *_a, **kw):
        pass


class _Factory:
    child = "entry"

    def Create(self, guid=None, owner=None):
        if _Factory.child == "entry":
            return SimpleNamespace(
                Guid=str(guid), guid=str(guid), ClassName="LexEntry",
                SensesOS=[], MorphoSyntaxAnalysesOC=[])
        sense = SimpleNamespace(
            Guid=str(guid), guid=str(guid), ClassName="LexSense", SensesOS=[])
        if owner is not None:
            owner.SensesOS.append(sense)
        return sense


@pytest.fixture
def closure_host(monkeypatch):
    lcm = types.ModuleType("SIL.LCModel")
    lcm.__getattr__ = lambda name: (lambda obj: obj)
    lcm.ILexEntryFactory = lcm.ILexSenseFactory = lambda f: f
    system = types.ModuleType("System")
    system.Guid = SimpleNamespace(Parse=str)
    sil = types.ModuleType("SIL")
    sil.LCModel = lcm
    for name, mod in (("SIL", sil), ("SIL.LCModel", lcm), ("System", system)):
        monkeypatch.setitem(sys.modules, name, mod)
    from gramtrans.Lib import residue
    monkeypatch.setattr(residue, "apply_residue", lambda *a, **k: None)
    for name in (
        "_create_and_wire_sense_msa",
        "_create_entry_owned_msas_without_sense",
        "_walk_entry_allomorphs",
        "_copy_supplemental_scalars",
        "_fill_custom_values",
        "_apply_reference_fields",
        "_report_dropped_entry_refs",
        "_resolve_sense_appendixes",
        "_resolve_sense_thesaurus_items",
        "_report_dropped_sense_scope_gaps",
        "_wire_subsense_msas",
    ):
        monkeypatch.setattr(categories, name, lambda *a, **k: None)
    monkeypatch.setattr(owned, "walk_owned_children", lambda *a, **k: None)
    _Factory.child = "sense"


def test_sense_sync_failure_reaches_exec_skips(closure_host):
    src_sense = SimpleNamespace(
        guid="s713", Guid="s713", ClassName="LexSense", SensesOS=[])
    src_entry = SimpleNamespace(
        guid="e713", Guid="e713", ClassName="LexEntry",
        SensesOS=[src_sense], MorphoSyntaxAnalysesOC=[])

    def _get_factory(iface_name):
        fac = _Factory()
        fac.child = "entry" if "Entry" in str(iface_name) else "sense"
        return fac

    target = SimpleNamespace(
        LexEntry=_Ops(),
        Senses=_RefusingSenseOps(),
        Cache=SimpleNamespace(
            DefaultAnalWs=1, LangProject=SimpleNamespace(LexDbOA=None)),
        GetFactory=_get_factory,
    )
    # ObjectsIn: fake host claims the enumeration surface; no orderings.
    source = SimpleNamespace(LexEntry=_Ops(), Senses=_RefusingSenseOps(),
                             ObjectsIn=lambda _iface: [])
    ctx = SimpleNamespace(
        target_handle=target,
        source_handle=source,
        _ws_map=None,
        _copy_set={},
        _exec_skips=[],
        _closure_category=GrammarCategory.STEMS,
    )
    throwaway: list = []
    categories._walk_lex_entry_closure(
        src_entry, ctx, None, GrammarCategory.STEMS, dropped=throwaway)

    assert throwaway == []
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category == GrammarCategory.STEMS
    assert skip.source_guid == "s713"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "SyncableProperties" in skip.detail
    assert "sense sync failed" in skip.detail