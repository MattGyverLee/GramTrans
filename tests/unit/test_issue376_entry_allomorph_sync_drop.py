"""Issue #376: entry and allomorph GetSyncableProperties/ApplySyncableProperties
failures emit drop records in the entry closure walk."""
from __future__ import annotations

import sys
import types
from types import SimpleNamespace

import pytest

from gramtrans.Lib import categories, owned, residue
from gramtrans.Lib.models import GrammarCategory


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
def fake_host(monkeypatch):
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
    for name in ("_create_and_wire_sense_msa",
                 "_create_entry_owned_msas_without_sense",
                 "_walk_entry_allomorphs",
                 "_copy_supplemental_scalars",
                 "_fill_custom_values",
                 "_apply_reference_fields",
                 "_report_dropped_entry_refs",
                 "_resolve_sense_appendixes",
                 "_resolve_sense_thesaurus_items",
                 "_report_dropped_sense_scope_gaps",
                 "_wire_subsense_msas"):
        monkeypatch.setattr(categories, name, lambda *a, **k: None)
    monkeypatch.setattr(owned, "walk_owned_children", lambda *a, **k: None)


def test_entry_sync_failure_is_reported(fake_host, monkeypatch):
    src_entry = SimpleNamespace(
        guid="e1", Guid="e1", ClassName="LexEntry",
        SensesOS=[], MorphoSyntaxAnalysesOC=[])
    target = SimpleNamespace(
        LexEntry=_RefusingOps(),
        Senses=_Ops(),
        Cache=SimpleNamespace(DefaultAnalWs=1, LangProject=SimpleNamespace(LexDbOA=None)),
        GetFactory=lambda _i: _Factory(),
    )
    # ObjectsIn: fake host claims the enumeration surface; no orderings.
    source = SimpleNamespace(LexEntry=_RefusingOps(), Senses=_Ops(),
                             ObjectsIn=lambda _iface: [])
    context = SimpleNamespace(
        target_handle=target,
        source_handle=source,
        _ws_map=None,
        _copy_set={},
    )
    dropped: list = []
    categories._walk_lex_entry_closure(
        src_entry, context, None, GrammarCategory.STEMS, dropped=dropped)
    assert len(dropped) == 1
    assert dropped[0].owner_guid == "e1"
    assert dropped[0].field_name == "SyncableProperties"
    assert "entry sync failed: TypeError" in dropped[0].reason


def test_allomorph_sync_failure_is_reported(monkeypatch):
    new_allo = SimpleNamespace(guid="allo1", ClassName="MoStemAllomorph")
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
            Allomorphs=SimpleNamespace(GetSyncableProperties=lambda _a: {"Form": "x"})),
        _ws_map=None,
    )
    entry = SimpleNamespace(
        guid="entry",
        AlternateFormsOS=[],
        LexemeFormOA=SimpleNamespace(guid="allo1", ClassName="MoStemAllomorph"),
    )
    dropped: list = []
    categories._walk_entry_allomorphs(
        entry, SimpleNamespace(LexemeFormOA=None, AlternateFormsOS=[]),
        ctx, None, {}, dropped=dropped)

    assert len(dropped) == 1
    assert dropped[0].owner_guid == "allo1"
    assert dropped[0].field_name == "SyncableProperties"
    assert "allomorph sync failed: TypeError" in dropped[0].reason