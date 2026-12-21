"""Issue #331 — failed LexSense / allomorph creates in the entry closure
report a DroppedItemRecord instead of vanishing silently."""
from __future__ import annotations

import sys
import types
from types import SimpleNamespace

import pytest

from gramtrans.Lib import categories, owned, residue
from gramtrans.Lib.models import GrammarCategory, RunContext


class _Owned(list):
    Add = list.append


class _Obj:
    def __init__(self, guid, class_name="", **attrs):
        self.Guid = self.guid = guid
        self.ClassName = class_name
        self.__dict__.update(attrs)


class _Factory:
    fail_sense_guid = None
    child = "entry"

    def Create(self, guid, owner=None):
        g = str(guid)
        if _Factory.child == "sense":
            if _Factory.fail_sense_guid and g == _Factory.fail_sense_guid:
                raise RuntimeError("sense create boom")
            new = _Obj(g, "LexSense", SensesOS=_Owned(), ExamplesOS=_Owned())
            if isinstance(owner, _Obj):
                owner.SensesOS.Add(new)
            return new
        new = _Obj(
            g, "LexEntry",
            SensesOS=_Owned(), PronunciationsOS=_Owned(), EtymologyOS=_Owned(),
            MorphoSyntaxAnalysesOC=_Owned(), LexemeFormOA=None,
            AlternateFormsOS=_Owned(),
        )
        return new


class _Target:
    def __init__(self):
        self._factory_calls = 0
        self.Cache = SimpleNamespace(
            DefaultAnalWs=1,
            LangProject=SimpleNamespace(LexDbOA=None),
        )
        self.LexEntry = SimpleNamespace(
            GetSyncableProperties=lambda _e: {},
            ApplySyncableProperties=lambda *a, **k: None,
        )
        self.Senses = SimpleNamespace(
            GetSyncableProperties=lambda _s: {},
            ApplySyncableProperties=lambda *a, **k: None,
        )
        self.Allomorphs = SimpleNamespace(
            GetSyncableProperties=lambda _a: {"Form": {}},
            ApplySyncableProperties=lambda *a, **k: None,
        )

    def GetFactory(self, iface):
        self._factory_calls += 1
        _Factory.child = "sense" if self._factory_calls > 1 else "entry"
        return _Factory()


@pytest.fixture
def fake_host(monkeypatch):
    lcm = types.ModuleType("SIL.LCModel")
    lcm.__getattr__ = lambda name: (lambda obj: obj)
    system = types.ModuleType("System")
    system.Guid = SimpleNamespace(Parse=str)
    sil = types.ModuleType("SIL")
    sil.LCModel = lcm
    for name, mod in (("SIL", sil), ("SIL.LCModel", lcm), ("System", system)):
        monkeypatch.setitem(sys.modules, name, mod)
    monkeypatch.setattr(residue, "apply_residue", lambda *a, **k: None)
    monkeypatch.setattr(categories, "_copy_supplemental_scalars", lambda *a, **k: None)
    monkeypatch.setattr(categories, "_fill_custom_values", lambda *a, **k: None)
    monkeypatch.setattr(categories, "_create_and_wire_sense_msa", lambda *a, **k: None)
    monkeypatch.setattr(categories, "_create_entry_owned_msas_without_sense", lambda *a, **k: None)
    monkeypatch.setattr(owned, "walk_owned_children", lambda *a, **k: None)
    monkeypatch.setattr(categories, "_apply_reference_fields", lambda *a, **k: None)


def _context(target):
    source = SimpleNamespace(
        LexEntry=SimpleNamespace(GetSyncableProperties=lambda _e: {}),
        Senses=SimpleNamespace(GetSyncableProperties=lambda _s: {}),
        Allomorphs=SimpleNamespace(GetSyncableProperties=lambda _a: {"Form": {}}),
    )
    return RunContext(
        source_handle=source,
        source_project_name="S",
        source_project_path="s",
        target_handle=target,
        target_project_name="T",
        target_project_path="t",
        run_id="GT-20261221-000000",
        started_at="2026-12-21T00:00:00Z",
    )


def test_sense_create_exception_emits_one_drop(fake_host, monkeypatch):
    monkeypatch.setattr(categories, "_walk_entry_allomorphs", lambda *a, **k: None)
    _Factory.fail_sense_guid = "s1"
    _Factory.child = "entry"
    src_entry = _Obj("e1", "LexEntry", CitationForm="dog", SensesOS=[
        _Obj("s1", "LexSense", Gloss="sense one"),
    ])
    target = _Target()
    dropped = []
    categories._walk_lex_entry_closure(
        src_entry, _context(target), None, GrammarCategory.STEMS, dropped=dropped,
    )
    assert len(dropped) == 1
    rec = dropped[0]
    assert rec.field_name == "SensesOS"
    assert rec.item_guid == "s1"
    assert rec.owner_guid == "e1"
    assert "sense create boom" in rec.reason


def test_allomorph_create_exception_emits_one_drop(fake_host, monkeypatch):
    src_entry = _Obj(
        "e1", "LexEntry",
        LexemeFormOA=_Obj("a1", "MoStemAllomorph", Form="stem"),
        AlternateFormsOS=[],
    )
    target = _Target()

    def _boom(factory, guid, kind):
        raise RuntimeError("allomorph create boom")

    monkeypatch.setattr(categories, "create_with_guid", _boom)
    dropped = []
    categories._walk_entry_allomorphs(
        src_entry,
        SimpleNamespace(LexemeFormOA=None, AlternateFormsOS=_Owned()),
        _context(target),
        None,
        {},
        dropped=dropped,
    )
    assert len(dropped) == 1
    assert dropped[0].field_name == "LexemeFormOA"
    assert dropped[0].item_guid == "a1"
    assert "allomorph create boom" in dropped[0].reason


def test_allomorph_create_none_emits_one_drop(fake_host, monkeypatch):
    src_entry = _Obj(
        "e1", "LexEntry",
        LexemeFormOA=None,
        AlternateFormsOS=[_Obj("a2", "MoAffixAllomorph", Form="aff")],
    )
    target = _Target()
    monkeypatch.setattr(categories, "create_with_guid", lambda *a, **k: None)
    dropped = []
    categories._walk_entry_allomorphs(
        src_entry,
        SimpleNamespace(LexemeFormOA=None, AlternateFormsOS=_Owned()),
        _context(target),
        None,
        {},
        dropped=dropped,
    )
    assert len(dropped) == 1
    assert dropped[0].field_name == "AlternateFormsOS"
    assert dropped[0].item_guid == "a2"
    assert dropped[0].reason == "create failed: factory returned None"