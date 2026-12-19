"""Issue #319 / #320: preserve source destinationClass on AddCustomField."""
from __future__ import annotations

import sys
import types

import pytest

from gramtrans.Lib import api as api_mod
from gramtrans.Lib import categories as cat_mod
from gramtrans.Lib.api import _add_custom_field_destination_class, _ensure_custom_fields
from gramtrans.Lib.models import CreateDefinitionAction, GrammarCategory

_CM_LOCATION = 12
_ST_TEXT = 33  # representative owning-type destination (StText in LCM)
_LIST_ROOT = "ad469eea-1234-5678-abcd-ef0123456789"


@pytest.fixture()
def fake_sil(monkeypatch):
    infra = types.ModuleType("SIL.LCModel.Infrastructure")
    infra.IFwMetaDataCacheManaged = lambda mdc: mdc
    cellar = types.ModuleType("SIL.LCModel.Core.Cellar")

    class _Cpt:
        def __init__(self, v):
            self._v = v

    cellar.CellarPropertyType = _Cpt
    core = types.ModuleType("SIL.LCModel.Core")
    core.Cellar = cellar
    system = types.ModuleType("System")

    class _Guid:
        @staticmethod
        def Parse(s):  # noqa: N802
            return s

        Empty = "00000000-0000-0000-0000-000000000000"

    system.Guid = _Guid
    lcm = types.ModuleType("SIL.LCModel")
    sil = types.ModuleType("SIL")
    sil.LCModel = lcm
    lcm.Infrastructure = infra
    lcm.Core = core
    monkeypatch.setitem(sys.modules, "SIL", sil)
    monkeypatch.setitem(sys.modules, "SIL.LCModel", lcm)
    monkeypatch.setitem(sys.modules, "SIL.LCModel.Infrastructure", infra)
    monkeypatch.setitem(sys.modules, "SIL.LCModel.Core", core)
    monkeypatch.setitem(sys.modules, "SIL.LCModel.Core.Cellar", cellar)
    monkeypatch.setitem(sys.modules, "System", system)
    monkeypatch.setattr(
        api_mod, "_persist_without_close", lambda *a, **k: None, raising=False
    )


class _FakeMdc:
    def __init__(self, dst_by_flid):
        self._dst = dst_by_flid
        self.calls: list = []

    def GetDstClsId(self, flid):  # noqa: N802
        return self._dst[flid]

    def AddCustomField(self, *args):  # noqa: N802
        self.calls.append(args)
        return 5002999


class _FakeProj:
    def __init__(self, mdc):
        self.Cache = types.SimpleNamespace(MetaDataCacheAccessor=mdc)
        self.CustomFields = types.SimpleNamespace(FindField=lambda *a: None)


def test_enumerate_harvests_destination_class_from_mdc(fake_sil):
    dst = {5016002: _CM_LOCATION}
    mdc = _FakeMdc(dst)

    class _MdcHolder:
        MetaDataCacheAccessor = mdc

    project = types.SimpleNamespace(
        Cache=_MdcHolder(),
        CustomFields=types.SimpleNamespace(
            GetAllFields=lambda cls: [(5016002, "Location", 24, _LIST_ROOT)]
        ),
    )
    rec = next(cat_mod._enumerate_custom_fields(project))
    assert rec.destination_class == _CM_LOCATION


def test_plan_action_carries_destination_class(fake_sil):
    piece = cat_mod._CustomFieldRecord(
        "LexSense",
        "Location",
        field_id=5016002,
        field_type=24,
        list_root_guid=_LIST_ROOT,
        destination_class=_CM_LOCATION,
    )
    act = cat_mod.custom_fields_plan_action(
        piece, types.SimpleNamespace(target_handle=object()), None
    )
    assert isinstance(act, CreateDefinitionAction)
    assert act.destination_class == _CM_LOCATION


@pytest.mark.parametrize(
    "field_type,dest,expected",
    [
        (13, 0, 0),
        (23, _ST_TEXT, _ST_TEXT),
        (24, 0, 7),
        (24, _CM_LOCATION, _CM_LOCATION),
    ],
)
def test_destination_class_mapping(field_type, dest, expected):
    act = CreateDefinitionAction(
        category=GrammarCategory.CUSTOM_FIELDS,
        source_guid="cf:LexSense:X",
        owner_class="LexSense",
        field_name="X",
        field_type=field_type,
        list_root_guid=_LIST_ROOT if field_type in (24, 26) else "",
        summary="",
        destination_class=dest,
    )
    assert _add_custom_field_destination_class(act) == expected


def test_ensure_custom_fields_passes_harvested_destination(fake_sil):
    mdc = _FakeMdc({})
    proj = _FakeProj(mdc)
    act = CreateDefinitionAction(
        category=GrammarCategory.CUSTOM_FIELDS,
        source_guid="cf:LexSense:Notes",
        owner_class="LexSense",
        field_name="Notes",
        field_type=23,
        list_root_guid="",
        summary="",
        destination_class=_ST_TEXT,
    )
    _ensure_custom_fields(proj, [act])
    assert len(mdc.calls) == 1
    assert mdc.calls[0][3] == _ST_TEXT