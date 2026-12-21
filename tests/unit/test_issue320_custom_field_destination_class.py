"""Issues #319/#320: AddCustomField must use the source destination class.

- OwningAtomic multiparagraph fields own ``StText`` (not destinationClass 0).
- List-backed fields may reference ``CmLocation`` (12) or other list item
  classes, not always ``CmPossibility`` (7).
"""
from __future__ import annotations

import sys
import types
from types import SimpleNamespace

import pytest

from gramtrans.Lib.api import _ensure_custom_fields
from gramtrans.Lib.models import CreateDefinitionAction, GrammarCategory

CPT_OWNING_ATOMIC = 23
CPT_REFATOMIC = 24
CPT_STRING = 13
_ST_TEXT_CLASS_ID = 17
_CM_LOCATION_CLASS_ID = 12
_LIST_ROOT = "ad469eea-1234-5678-abcd-ef0123456789"


@pytest.fixture()
def fake_sil(monkeypatch):
    cellar = types.ModuleType("SIL.LCModel.Core.Cellar")
    cellar.CellarPropertyType = lambda n: n
    infra = types.ModuleType("SIL.LCModel.Infrastructure")
    infra.IFwMetaDataCacheManaged = lambda mdc: mdc
    system = types.ModuleType("System")
    _empty = "00000000-0000-0000-0000-000000000000"
    system.Guid = type("Guid", (), {
        "Parse": staticmethod(lambda s: s),
        "Empty": _empty,
    })
    lcm = types.ModuleType("SIL.LCModel")
    sil = types.ModuleType("SIL")
    sil.LCModel = lcm
    lcm.Infrastructure = infra
    lcm.Core = types.SimpleNamespace(Cellar=cellar)
    monkeypatch.setitem(sys.modules, "SIL", sil)
    monkeypatch.setitem(sys.modules, "SIL.LCModel", lcm)
    monkeypatch.setitem(sys.modules, "SIL.LCModel.Infrastructure", infra)
    monkeypatch.setitem(sys.modules, "SIL.LCModel.Core.Cellar", cellar)
    monkeypatch.setitem(sys.modules, "System", system)
    monkeypatch.setattr(
        "gramtrans.Lib.api._persist_without_close", lambda *_a, **_k: None)


class _RecordingMdc:
    def __init__(self):
        self.calls: list = []

    def AddCustomField(self, *args):
        self.calls.append(args)
        return 9001


def _proj(mdc):
    return SimpleNamespace(
        Cache=SimpleNamespace(MetaDataCacheAccessor=mdc),
        CustomFields=SimpleNamespace(FindField=lambda *_a: None),
    )


def _action(field_type, *, destination_class=0, list_root_guid=""):
    return CreateDefinitionAction(
        category=GrammarCategory.CUSTOM_FIELDS,
        source_guid="cf:LexSense:Field",
        owner_class="LexSense",
        field_name="Field",
        field_type=field_type,
        list_root_guid=list_root_guid,
        summary="test",
        destination_class=destination_class,
    )


def test_owning_atomic_uses_st_text_destination(fake_sil):
    mdc = _RecordingMdc()
    _ensure_custom_fields(_proj(mdc), [_action(
        CPT_OWNING_ATOMIC, destination_class=_ST_TEXT_CLASS_ID)])
    assert len(mdc.calls) == 1
    args = mdc.calls[0]
    assert len(args) == 7
    assert args[3] == _ST_TEXT_CLASS_ID


def test_list_field_uses_source_destination_not_hardcoded_possibility(fake_sil):
    mdc = _RecordingMdc()
    _ensure_custom_fields(_proj(mdc), [_action(
        CPT_REFATOMIC,
        destination_class=_CM_LOCATION_CLASS_ID,
        list_root_guid=_LIST_ROOT,
    )])
    args = mdc.calls[0]
    assert args[3] == _CM_LOCATION_CLASS_ID
    assert args[6] == _LIST_ROOT


def test_value_type_still_passes_zero_destination(fake_sil):
    mdc = _RecordingMdc()
    _ensure_custom_fields(_proj(mdc), [_action(CPT_STRING, destination_class=0)])
    args = mdc.calls[0]
    assert args[3] == 0