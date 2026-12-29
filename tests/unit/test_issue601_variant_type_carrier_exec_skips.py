"""Issue #601: variant_types_execute_action Carrier B reaches exec_skips."""
from __future__ import annotations

import sys
import types
from types import SimpleNamespace
from unittest.mock import MagicMock

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    PlannedAction,
    SkipReason,
    WSMapping,
)


class _FakeVariantType:
    def __init__(self, guid: str) -> None:
        self.guid = guid.lower()


def _run_carrier_failure(monkeypatch, *, dropped, exec_skips, vt_guid: str,
                         carrier_side_effect):
    src_obj = _FakeVariantType(vt_guid)
    new_vt = SimpleNamespace()

    monkeypatch.setattr(
        categories, "_walk_possibilities_via_lexdb",
        lambda _src, _name, **_k: iter([src_obj]),
    )
    monkeypatch.setattr(
        categories, "_guid_str_from",
        lambda obj: getattr(obj, "guid", "") or "",
    )
    monkeypatch.setattr(
        categories, "_source_possibility_parent_guid",
        lambda _obj: None,
    )
    factory = SimpleNamespace(Create=lambda _g: new_vt)
    monkeypatch.setattr(
        categories, "_entry_type_factory_for_source",
        lambda _src, _tgt, **_k: (factory, "ILexEntryTypeFactory"),
    )
    monkeypatch.setattr(categories, "_safe_add_to_owner", lambda *a, **k: None)
    monkeypatch.setattr(
        categories, "_copy_multistrings_ws_mapped",
        lambda *a, **k: None,
    )
    monkeypatch.setattr(categories, "_copy_infl_type_glosses", lambda *a, **k: None)

    fake_lcm = types.ModuleType("SIL.LCModel")

    def _ident(x):
        return x

    for name in ("ICmObject", "ICmPossibility", "ICmPossibilityList"):
        setattr(fake_lcm, name, _ident)
    fake_system = types.ModuleType("System")
    fake_system.Guid = type("G", (), {"Parse": staticmethod(lambda s: s)})
    monkeypatch.setitem(sys.modules, "SIL", types.ModuleType("SIL"))
    monkeypatch.setitem(sys.modules, "SIL.LCModel", fake_lcm)
    monkeypatch.setitem(sys.modules, "System", fake_system)

    variant_list = SimpleNamespace(PossibilitiesOS=SimpleNamespace())
    lex_db = SimpleNamespace(VariantEntryTypesOA=variant_list)
    lang_project = SimpleNamespace(LexDbOA=lex_db)
    cache = SimpleNamespace(DefaultAnalWs=1, LangProject=lang_project)
    target = SimpleNamespace(Cache=cache)
    source = object()
    ctx = SimpleNamespace(
        source_handle=source,
        target_handle=target,
        _dropped=dropped,
        _exec_skips=exec_skips,
    )
    monkeypatch.setattr(
        "gramtrans.Lib.residue.apply_carrier_b",
        MagicMock(side_effect=carrier_side_effect),
    )
    action = PlannedAction(
        category=GrammarCategory.VARIANT_TYPES,
        source_guid=vt_guid,
        intended_target_guid=vt_guid,
        summary="t",
    )
    categories.variant_types_execute_action(
        action, ctx, WSMapping(entries=()), "tag")


def test_variant_type_carrier_b_reaches_exec_skips_when_dropped_none(monkeypatch):
    exec_skips: list = []
    vt_guid = "variant-carrier-601a"
    _run_carrier_failure(
        monkeypatch,
        dropped=None,
        exec_skips=exec_skips,
        vt_guid=vt_guid,
        carrier_side_effect=RuntimeError("stamp failed"),
    )
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.VARIANT_TYPES
    assert skip.source_guid == vt_guid
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "ImportResidue" in skip.detail
    assert "stamp failed" in skip.detail


def test_variant_type_carrier_b_reaches_dropped_when_wired(monkeypatch):
    dropped: list[DroppedItemRecord] = []
    exec_skips: list = []
    vt_guid = "variant-carrier-601b"
    _run_carrier_failure(
        monkeypatch,
        dropped=dropped,
        exec_skips=exec_skips,
        vt_guid=vt_guid,
        carrier_side_effect=ValueError("no desc"),
    )
    assert len(dropped) == 1
    rec = dropped[0]
    assert rec.owner_kind == "ILexEntryTypeFactory"
    assert rec.field_name == "ImportResidue"
    assert rec.owner_guid == vt_guid
    assert "no desc" in rec.reason
    assert exec_skips == []