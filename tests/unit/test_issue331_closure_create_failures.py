"""Issue #331: failed sense or allomorph create in the entry closure must drop-report."""
from __future__ import annotations

import sys
import types
from types import SimpleNamespace

import pytest

from gramtrans.Lib import categories, owned
from gramtrans.Lib.models import GrammarCategory


@pytest.fixture
def lcm_host(monkeypatch):
    lcm = types.ModuleType("SIL.LCModel")
    lcm.__getattr__ = lambda name: (lambda obj: obj)
    sil = types.ModuleType("SIL")
    sil.LCModel = lcm
    monkeypatch.setitem(sys.modules, "SIL", sil)
    monkeypatch.setitem(sys.modules, "SIL.LCModel", lcm)
    from gramtrans.Lib import residue
    monkeypatch.setattr(residue, "apply_residue", lambda *_a: None)


def test_allomorph_create_exception_emits_drop(monkeypatch, lcm_host):
    monkeypatch.setattr(categories, "create_with_guid",
                        lambda *_a, **_k: (_ for _ in ()).throw(
                            RuntimeError("factory refused")))

    allo = SimpleNamespace(
        guid="allo-1", ClassName="MoStemAllomorph",
        MorphTypeRA=None, PhoneEnvRC=None, StemNameRA=None)
    entry = SimpleNamespace(
        guid="entry-1", LexemeFormOA=allo, AlternateFormsOS=[])
    monkeypatch.setattr(owned, "reproduce_allomorph_hung_data", lambda *_a: None)
    monkeypatch.setattr(categories, "_fill_custom_values", lambda *_a: None)
    monkeypatch.setattr(categories, "_apply_reference_fields", lambda *_a: None)
    monkeypatch.setattr(categories, "_apply_msenv_struct", lambda *_a: None)

    dropped = []
    ctx = SimpleNamespace(
        target_handle=SimpleNamespace(
            Cache=SimpleNamespace(DefaultAnalWs=1),
            GetFactory=lambda iface: iface,
            Allomorphs=SimpleNamespace(
                ApplySyncableProperties=lambda *_a, **_k: None)),
        source_handle=SimpleNamespace(Allomorphs=SimpleNamespace(
            GetSyncableProperties=lambda _a: {"Form": {"etu": "a"}})),
        _ws_map=None)
    new_entry = SimpleNamespace(LexemeFormOA=None, AlternateFormsOS=SimpleNamespace(
        Add=lambda _o: None))
    categories._walk_entry_allomorphs(
        entry, new_entry, ctx, None, {}, dropped=dropped)

    assert len(dropped) == 1
    rec = dropped[0]
    assert rec.field_name == "LexemeFormOA"
    assert rec.item_guid == "allo-1"
    assert "factory refused" in rec.reason


def test_allomorph_create_none_emits_drop(monkeypatch, lcm_host):
    monkeypatch.setattr(categories, "create_with_guid", lambda *_a, **_k: None)
    monkeypatch.setattr(owned, "reproduce_allomorph_hung_data", lambda *_a: None)
    monkeypatch.setattr(categories, "_fill_custom_values", lambda *_a: None)
    monkeypatch.setattr(categories, "_apply_reference_fields", lambda *_a: None)
    monkeypatch.setattr(categories, "_apply_msenv_struct", lambda *_a: None)

    allo = SimpleNamespace(
        guid="allo-2", ClassName="MoAffixAllomorph",
        MorphTypeRA=None, PhoneEnvRC=None, StemNameRA=None)
    entry = SimpleNamespace(
        guid="entry-2", LexemeFormOA=None, AlternateFormsOS=[allo])
    dropped = []
    ctx = SimpleNamespace(
        target_handle=SimpleNamespace(
            Cache=SimpleNamespace(DefaultAnalWs=1),
            GetFactory=lambda iface: iface,
            Allomorphs=SimpleNamespace(
                ApplySyncableProperties=lambda *_a, **_k: None)),
        source_handle=SimpleNamespace(Allomorphs=SimpleNamespace(
            GetSyncableProperties=lambda _a: {"Form": {"etu": "b"}})),
        _ws_map=None)
    new_entry = SimpleNamespace(LexemeFormOA=None, AlternateFormsOS=SimpleNamespace(
        Add=lambda _o: None))
    categories._walk_entry_allomorphs(
        entry, new_entry, ctx, None, {}, dropped=dropped)

    assert len(dropped) == 1
    assert dropped[0].field_name == "AlternateFormsOS"
    assert dropped[0].item_guid == "allo-2"
    assert "returned None" in dropped[0].reason


@pytest.fixture
def closure_host(monkeypatch):
    lcm = types.ModuleType("SIL.LCModel")
    lcm.__getattr__ = lambda name: (lambda obj: obj)
    system = types.ModuleType("System")
    system.Guid = SimpleNamespace(Parse=lambda s: s)
    sil = types.ModuleType("SIL")
    sil.LCModel = lcm
    for name, mod in (("SIL", sil), ("SIL.LCModel", lcm), ("System", system)):
        monkeypatch.setitem(sys.modules, name, mod)
    from gramtrans.Lib import residue
    monkeypatch.setattr(residue, "apply_residue", lambda *a, **k: None)
    monkeypatch.setattr(categories, "_fill_custom_values", lambda *a, **k: None)
    monkeypatch.setattr(categories, "_copy_supplemental_scalars", lambda *a, **k: None)
    monkeypatch.setattr(categories, "_apply_reference_fields", lambda *a, **k: None)
    monkeypatch.setattr(categories, "_report_dropped_entry_refs", lambda *a, **k: None)
    monkeypatch.setattr(owned, "walk_owned_children", lambda *a, **k: None)
    monkeypatch.setattr(categories, "_walk_entry_allomorphs", lambda *a, **k: None)
    monkeypatch.setattr(categories, "_create_and_wire_sense_msa", lambda *a, **k: None)
    monkeypatch.setattr(categories, "_wire_subsense_msas", lambda *a, **k: None)
    monkeypatch.setattr(categories, "_report_dropped_sense_scope_gaps", lambda *a, **k: None)
    monkeypatch.setattr(categories, "_create_entry_owned_msas_without_sense",
                        lambda *a, **k: None)

    class _SenseFactory:
        fail = False

        def Create(self, guid, entry):
            if self.fail:
                raise RuntimeError("sense create refused")
            sense = SimpleNamespace(
                guid=str(guid), Guid=guid, SensesOS=[], ExamplesOS=[])
            entry.SensesOS.Add(sense)
            return sense

    class _EntryFactory:
        def Create(self, guid, _lex_db):
            return SimpleNamespace(
                guid=str(guid), Guid=guid, SensesOS=SimpleNamespace(Add=list.append))

    sense_factory = _SenseFactory()
    _factory_calls: list = []

    def _get_factory(iface):
        _factory_calls.append(iface)
        return _EntryFactory() if len(_factory_calls) == 1 else sense_factory

    target = SimpleNamespace(
        GetFactory=_get_factory,
        Cache=SimpleNamespace(
            DefaultAnalWs=1,
            LangProject=SimpleNamespace(LexDbOA=object())),
        LexEntry=SimpleNamespace(
            ApplySyncableProperties=lambda *a, **k: None))
    # ObjectsIn: fake host claims the enumeration surface; no orderings.
    source = SimpleNamespace(LexEntry=SimpleNamespace(
        GetSyncableProperties=lambda _e: {}),
        ObjectsIn=lambda _iface: [])
    ctx = SimpleNamespace(
        target_handle=target, source_handle=source, _ws_map=None)
    return sense_factory, ctx


def test_sense_create_exception_emits_drop(closure_host):
    sense_factory, ctx = closure_host
    sense_factory.fail = True
    sense = SimpleNamespace(guid="sense-1", Guid="sense-1")
    entry = SimpleNamespace(
        guid="entry-3", Guid="entry-3", SensesOS=[sense],
        MorphoSyntaxAnalysesOC=[])
    dropped: list = []
    categories._walk_lex_entry_closure(
        entry, ctx, "tag", GrammarCategory.STEMS, dropped=dropped)
    assert len(dropped) == 1
    assert dropped[0].field_name == "SensesOS"
    assert dropped[0].item_guid == "sense-1"
    assert "sense create refused" in dropped[0].reason