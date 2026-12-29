"""Issue #711: entry/allomorph sync failures reach exec_skips without _dropped."""
from __future__ import annotations

import sys
import types
from types import SimpleNamespace

import pytest

from gramtrans.Lib import categories, owned, residue
from gramtrans.Lib.models import GrammarCategory, SkipReason


class _RefusingOps:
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
    def Create(self, guid=None, owner=None):
        return SimpleNamespace(
            Guid=str(guid), guid=str(guid), ClassName="LexEntry",
            SensesOS=[], MorphoSyntaxAnalysesOC=[])


@pytest.fixture
def closure_host(monkeypatch):
    lcm = types.ModuleType("SIL.LCModel")
    lcm.__getattr__ = lambda name: (lambda obj: obj)
    lcm.ILexEntryFactory = lcm.ILexSenseFactory = lambda f: f
    lcm.ILexDb = lambda db: db
    system = types.ModuleType("System")
    system.Guid = SimpleNamespace(Parse=str)
    sil = types.ModuleType("SIL")
    sil.LCModel = lcm
    for name, mod in (("SIL", sil), ("SIL.LCModel", lcm), ("System", system)):
        monkeypatch.setitem(sys.modules, name, mod)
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


def test_entry_sync_failure_reaches_exec_skips(closure_host):
    src_entry = SimpleNamespace(
        guid="e711", Guid="e711", ClassName="LexEntry",
        SensesOS=[], MorphoSyntaxAnalysesOC=[])
    target = SimpleNamespace(
        LexEntry=_RefusingOps(),
        Senses=_Ops(),
        Cache=SimpleNamespace(
            DefaultAnalWs=1, LangProject=SimpleNamespace(LexDbOA=None)),
        GetFactory=lambda _i: _Factory(),
    )
    # ObjectsIn: fake host claims the enumeration surface; no orderings.
    source = SimpleNamespace(LexEntry=_RefusingOps(), Senses=_Ops(),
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
    assert skip.source_guid == "e711"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "SyncableProperties" in skip.detail
    assert "entry sync failed" in skip.detail


def test_allomorph_sync_failure_reaches_exec_skips(monkeypatch):
    new_allo = SimpleNamespace(guid="allo711", ClassName="MoStemAllomorph")
    lcm = types.ModuleType("SIL.LCModel")
    lcm.ILexEntry = lcm.IMoStemAllomorphFactory = lambda o: o
    lcm.IMoAffixAllomorphFactory = lambda o: o
    lcm.ICmObject = lambda o: SimpleNamespace(
        Guid=o.guid, ClassName=getattr(o, "ClassName", None))
    monkeypatch.setitem(sys.modules, "SIL.LCModel", lcm)
    monkeypatch.setattr(categories, "_guid_str_from", lambda o: o.guid)
    monkeypatch.setattr(categories, "create_with_guid", lambda *_a: new_allo)
    monkeypatch.setattr(categories, "_apply_reference_fields", lambda *_a, **_k: None)
    monkeypatch.setattr(categories, "_fill_custom_values", lambda *_a, **_k: None)
    monkeypatch.setattr(residue, "apply_residue", lambda *_a, **_k: None)
    monkeypatch.setattr(owned, "reproduce_allomorph_hung_data", lambda *_a, **_k: None)

    ctx = SimpleNamespace(
        target_handle=SimpleNamespace(
            Cache=SimpleNamespace(DefaultAnalWs=1),
            GetFactory=lambda i: i,
            Allomorphs=_RefusingOps()),
        source_handle=SimpleNamespace(
            Allomorphs=SimpleNamespace(
                GetSyncableProperties=lambda _a: {"Form": "x"})),
        _ws_map=None,
        _exec_skips=[],
        _closure_category=GrammarCategory.AFFIXES,
    )
    entry = SimpleNamespace(
        guid="entry711",
        AlternateFormsOS=[],
        LexemeFormOA=SimpleNamespace(
            guid="allo711", ClassName="MoStemAllomorph"),
    )
    throwaway: list = []
    categories._walk_entry_allomorphs(
        entry, SimpleNamespace(LexemeFormOA=None, AlternateFormsOS=[]),
        ctx, None, {}, dropped=throwaway)

    assert throwaway == []
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category == GrammarCategory.AFFIXES
    assert skip.source_guid == "allo711"
    assert "allomorph sync failed" in skip.detail