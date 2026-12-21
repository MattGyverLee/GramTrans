"""Issue #434: closure sense/allomorph create failures reach exec_skips without _dropped."""
from __future__ import annotations

import sys
import types
from types import SimpleNamespace

import pytest

from gramtrans.Lib import categories, owned
from gramtrans.Lib.models import GrammarCategory, SkipReason


@pytest.fixture
def lcm_host(monkeypatch):
    lcm = types.ModuleType("SIL.LCModel")
    lcm.__getattr__ = lambda name: (lambda obj: obj)
    system = types.ModuleType("System")
    system.Guid = SimpleNamespace(Parse=lambda s: s)
    sil = types.ModuleType("SIL")
    sil.LCModel = lcm
    for name, mod in (("SIL", sil), ("SIL.LCModel", lcm), ("System", system)):
        monkeypatch.setitem(sys.modules, name, mod)
    from gramtrans.Lib import residue
    monkeypatch.setattr(residue, "apply_residue", lambda *_a, **_k: None)
    monkeypatch.setattr(owned, "reproduce_allomorph_hung_data", lambda *_a, **_k: None)
    monkeypatch.setattr(categories, "_fill_custom_values", lambda *_a, **_k: None)
    monkeypatch.setattr(categories, "_apply_reference_fields", lambda *_a, **_k: None)
    monkeypatch.setattr(categories, "_apply_msenv_struct", lambda *_a, **_k: None)


def test_allomorph_create_reaches_exec_skips_without_dropped_collector(
    monkeypatch, lcm_host,
):
    monkeypatch.setattr(
        categories, "create_with_guid",
        lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("no factory")),
    )
    allo = SimpleNamespace(
        guid="allo-x", ClassName="MoStemAllomorph",
        MorphTypeRA=None, PhoneEnvRC=None, StemNameRA=None)
    entry = SimpleNamespace(
        guid="entry-x", LexemeFormOA=allo, AlternateFormsOS=[])
    ctx = SimpleNamespace(
        target_handle=SimpleNamespace(
            Cache=SimpleNamespace(DefaultAnalWs=1),
            GetFactory=lambda iface: iface,
            Allomorphs=SimpleNamespace(
                ApplySyncableProperties=lambda *_a, **_k: None)),
        source_handle=SimpleNamespace(Allomorphs=SimpleNamespace(
            GetSyncableProperties=lambda _a: {"Form": {"etu": "a"}})),
        _ws_map=None,
        _exec_skips=[],
        _closure_category=GrammarCategory.AFFIXES)
    new_entry = SimpleNamespace(
        LexemeFormOA=None,
        AlternateFormsOS=SimpleNamespace(Add=lambda _o: None))
    throwaway: list = []
    categories._walk_entry_allomorphs(
        entry, new_entry, ctx, None, {}, dropped=throwaway)

    assert throwaway == []
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category == GrammarCategory.AFFIXES
    assert skip.source_guid == "entry-x"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "LexemeFormOA" in skip.detail
    assert "no factory" in skip.detail