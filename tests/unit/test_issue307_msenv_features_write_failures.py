"""Issue #307: every failed create/assign on the `MsEnvFeaturesOA` Move leg
emits a drop record, and Preview makes the same factory check as Move.

Failures raise `RuntimeError`, standing in for the .NET exceptions a live LCM
write raises (which are neither `AttributeError` nor `TypeError`).
"""

import pytest

from gramtrans.Lib import owned
from gramtrans.Lib.models import ReferenceAction

from test_028_msenv_feature_struct import (
    _FakeAffixAllomorph,
    _FakeClosedFeature,
    _FakeClosedValue,
    _FakeClosedValueFactory,
    _FakeCtx,
    _FakeFeatStruc,
    _FakeNewAffixAllomorph,
    _FakeSymFeatVal,
    _FakeTarget,
    _src_spec,
)

FS = "IFsFeatStrucFactory"
CV = "IFsClosedValueFactory"


def _boom(*_args, **_kwargs):
    raise RuntimeError("LCM refused the write")


class _RaisingFactory:
    Create = staticmethod(_boom)


class _NoneFactory:
    def Create(self, guid=None):
        return None


class _Returning:
    """Factory whose `Create` returns whatever `make(guid)` builds."""

    def __init__(self, make):
        self._make = make

    def Create(self, guid=None):
        return self._make(str(guid))


class _UnassignableAllomorph(_FakeNewAffixAllomorph):
    MsEnvFeaturesOA = property(lambda self: None, _boom)

    def __init__(self, guid):
        self.Guid = self.guid = guid


class _UnwirableClosedValue(_FakeClosedValue):
    ValueRA = property(lambda self: None, _boom)

    def __init__(self, guid):
        self.Guid = self.guid = guid


class _RefusingCollection(list):
    Add = staticmethod(_boom)


def _struc_refusing_add(guid):
    struc = _FakeFeatStruc(guid)
    struc.FeatureSpecsOC = _RefusingCollection()
    return struc


def _struc_without_collection(guid):
    struc = _FakeFeatStruc(guid)
    del struc.FeatureSpecsOC
    return struc


def _case(**factories):
    """Source allomorph with two specs that both resolve in the target."""
    target = _FakeTarget(features=[_FakeClosedFeature(
        "feat", values=[_FakeSymFeatVal("val-1"), _FakeSymFeatVal("val-2")])])
    target._factories.update(factories)
    src = _FakeAffixAllomorph("allo", msenv_features=_FakeFeatStruc("fs", specs=[
        _src_spec("cv-1", "feat", "val-1"), _src_spec("cv-2", "feat", "val-2")]))
    return src, _FakeCtx(target)


def _move(src, ctx, new_allo=None):
    new_allo = new_allo or _FakeNewAffixAllomorph("allo")
    dropped: list = []
    owned.reproduce_moaffix_msenv_data(src, new_allo, ctx, "tag", {}, dropped)
    return new_allo, dropped


def _preview(src, ctx):
    dropped: list = []
    records = owned._plan_moaffix_msenv_decisions(src, ctx, {}, dropped)
    return records, dropped


def _assert_field_drop(dropped, reason):
    assert len(dropped) == 1
    rec = dropped[0]
    assert (rec.owner_kind, rec.owner_guid, rec.field_name, rec.item_guid) == (
        "MoAffixAllomorph", "allo", "MsEnvFeaturesOA", "fs")
    assert rec.reason == reason


@pytest.mark.parametrize("missing", [FS, CV])
@pytest.mark.parametrize("how", ["raises", "none"])
def test_unobtainable_factory_same_drop_in_preview_and_move(missing, how):
    src, ctx = _case()
    if how == "raises":  # GetService raises KeyError
        del ctx.target_handle._factories[missing]
    else:
        ctx.target_handle._factories[missing] = None

    new_allo, move_dropped = _move(src, ctx)
    records, preview_dropped = _preview(src, ctx)

    _assert_field_drop(move_dropped, owned._MSENV_FEATSTRUC_UNCREATABLE_REASON)
    assert preview_dropped == move_dropped
    # Issue #283: no LINK for a value that cannot arrive -- one field
    # REPORT_DROPPED record Move applies verbatim instead.
    assert len(records) == 1
    assert records[0].action == ReferenceAction.REPORT_DROPPED
    assert records[0].reason == owned._MSENV_FEATSTRUC_UNCREATABLE_REASON
    assert new_allo.MsEnvFeaturesOA is None


@pytest.mark.parametrize("factory", [_RaisingFactory(), _NoneFactory()])
def test_failed_structure_create_is_reported(factory):
    src, ctx = _case(**{FS: factory})
    new_allo, dropped = _move(src, ctx)
    _assert_field_drop(dropped, owned._MSENV_FEATSTRUC_WRITE_FAILED_REASON)
    assert new_allo.MsEnvFeaturesOA is None


def test_failed_structure_assignment_is_reported():
    src, ctx = _case()
    _, dropped = _move(src, ctx, _UnassignableAllomorph("allo"))
    _assert_field_drop(dropped, owned._MSENV_FEATSTRUC_WRITE_FAILED_REASON)


@pytest.mark.parametrize("factories", [
    {CV: _RaisingFactory()},
    {CV: _NoneFactory()},
    {CV: _Returning(_UnwirableClosedValue)},
    {FS: _Returning(_struc_refusing_add)},
    {FS: _Returning(_struc_without_collection)},
], ids=["create-raises", "create-none", "wire", "add", "no-collection"])
def test_every_failed_spec_is_reported_and_no_empty_structure_left(factories):
    src, ctx = _case(**factories)
    new_allo, dropped = _move(src, ctx)
    assert [r.item_guid for r in dropped] == ["val-1", "val-2"]
    # R6/#869: Add failures append " ({detail})" to the reason.
    assert all(r.reason.startswith(
        owned._MSENV_FEATSPEC_WRITE_FAILED_REASON) for r in dropped)
    assert new_allo.MsEnvFeaturesOA is None


def test_one_failed_spec_keeps_the_rest():
    good = _FakeClosedValueFactory()
    src, ctx = _case(**{CV: _Returning(
        lambda g: _UnwirableClosedValue(g) if g == "cv-1" else good.Create(g))})
    new_allo, dropped = _move(src, ctx)
    assert [r.item_guid for r in dropped] == ["val-1"]
    assert [s.ValueRA.guid for s in new_allo.MsEnvFeaturesOA.FeatureSpecsOC] == [
        "val-2"]


def test_preview_never_creates_and_still_links_when_factories_exist():
    src, ctx = _case(**{FS: _RaisingFactory(), CV: _RaisingFactory()})
    records, dropped = _preview(src, ctx)
    assert [r.action for r in records] == [ReferenceAction.LINK] * 2
    assert dropped == []
