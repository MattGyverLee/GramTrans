"""Issue #755: flexicon sync failures in the entry closure reach exec_skips."""
from __future__ import annotations

import sys
import types
from types import SimpleNamespace

import pytest

from gramtrans.Lib import categories, owned
from gramtrans.Lib.models import GrammarCategory, SkipReason


class _RefusingEntryOps:
    def GetSyncableProperties(self, _src):
        return {}

    def ApplySyncableProperties(self, _new, _props, ws_map=None, **kw):
        raise TypeError("sync refused")


class _SenseOps:
    def GetSyncableProperties(self, _obj):
        return {}

    def ApplySyncableProperties(self, *_a, **kw):
        pass


class _EntryFactory:
    def Create(self, guid=None, _lex_db=None):
        return SimpleNamespace(
            Guid=str(guid), guid=str(guid), ClassName="LexEntry",
            SensesOS=[], MorphoSyntaxAnalysesOC=[])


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


def test_entry_sync_failure_reaches_exec_skips_without_dropped_collector(
    fake_host,
):
    src_entry = SimpleNamespace(
        guid="e1", Guid="e1", ClassName="LexEntry",
        SensesOS=[], MorphoSyntaxAnalysesOC=[])
    target = SimpleNamespace(
        LexEntry=_RefusingEntryOps(),
        Senses=_SenseOps(),
        Cache=SimpleNamespace(
            DefaultAnalWs=1, LangProject=SimpleNamespace(LexDbOA=None)),
        GetFactory=lambda _i: _EntryFactory(),
    )
    # ObjectsIn: fake host claims the enumeration surface; no orderings.
    source = SimpleNamespace(LexEntry=_RefusingEntryOps(), Senses=_SenseOps(),
                             ObjectsIn=lambda _iface: [])
    context = SimpleNamespace(
        target_handle=target,
        source_handle=source,
        _ws_map=None,
        _copy_set={},
        _exec_skips=[],
    )
    categories._walk_lex_entry_closure(
        src_entry, context, None, GrammarCategory.AFFIXES)
    assert len(context._exec_skips) == 1
    skip = context._exec_skips[0]
    assert skip.category == GrammarCategory.AFFIXES
    assert skip.source_guid == "e1"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "SyncableProperties" in skip.detail
    assert "entry sync failed: TypeError" in skip.detail