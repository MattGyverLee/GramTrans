"""Issue #374: sense GetSyncableProperties/ApplySyncableProperties failure
emits a drop record in `_walk_lex_entry_closure`."""
import sys
import types
from types import SimpleNamespace

import pytest

from gramtrans.Lib import categories, owned
from gramtrans.Lib.models import GrammarCategory


class _RefusingSenseOps:
    def GetSyncableProperties(self, _src):
        return {}

    def ApplySyncableProperties(self, _new, _props, ws_map=None, **kw):
        raise TypeError("sync refused")


class _Ops:
    def GetSyncableProperties(self, _obj):
        return {}

    def ApplySyncableProperties(self, _obj, _props, ws_map=None, **kw):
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
def fake_host(monkeypatch):
    lcm = types.ModuleType("SIL.LCModel")
    lcm.__getattr__ = lambda name: (lambda obj: obj)
    system = types.ModuleType("System")
    system.Guid = SimpleNamespace(Parse=str)
    sil = types.ModuleType("SIL")
    sil.LCModel = lcm
    for name, mod in (("SIL", sil), ("SIL.LCModel", lcm), ("System", system)):
        monkeypatch.setitem(sys.modules, name, mod)
    from gramtrans.Lib import residue
    monkeypatch.setattr(residue, "apply_residue", lambda *a, **k: None)
    monkeypatch.setattr(
        categories, "create_with_guid", lambda f, guid, kind: f.Create(guid))
    for name in ("_create_and_wire_sense_msa",
                 "_create_entry_owned_msas_without_sense",
                 "_walk_entry_allomorphs",
                 "_copy_supplemental_scalars",
                 "_fill_custom_values",
                 "_apply_reference_fields",
                 "_report_dropped_entry_refs",
                 "_resolve_sense_appendixes",
                 "_resolve_sense_thesaurus_items",
                 "_report_dropped_sense_scope_gaps"):
        monkeypatch.setattr(categories, name, lambda *a, **k: None)
    monkeypatch.setattr(owned, "walk_owned_children", lambda *a, **k: None)
    _Factory.child = "sense"


def test_sense_sync_failure_is_reported(fake_host, monkeypatch):
    src_sense = SimpleNamespace(
        guid="s1", Guid="s1", ClassName="LexSense", SensesOS=[])
    src_entry = SimpleNamespace(
        guid="e1", Guid="e1", ClassName="LexEntry",
        SensesOS=[src_sense], MorphoSyntaxAnalysesOC=[])
    def _get_factory(iface_name):
        fac = _Factory()
        if "Sense" in str(iface_name):
            _Factory.child = "sense"
        else:
            _Factory.child = "entry"
        return fac

    target = SimpleNamespace(
        Senses=_RefusingSenseOps(),
        LexEntry=_Ops(),
        Cache=SimpleNamespace(DefaultAnalWs=1, LangProject=SimpleNamespace(LexDbOA=None)),
        GetFactory=_get_factory,
    )
    # ObjectsIn: fake host claims the enumeration surface; no orderings.
    source = SimpleNamespace(Senses=_RefusingSenseOps(), LexEntry=_Ops(),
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
    assert dropped[0].owner_guid == "s1"
    assert dropped[0].field_name == "SyncableProperties"
    assert "sense sync failed: TypeError" in dropped[0].reason