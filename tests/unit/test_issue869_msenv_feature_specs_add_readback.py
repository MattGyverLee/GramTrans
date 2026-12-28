"""Issue #869: MsEnvFeaturesOA FeatureSpecsOC.Add read-back after silent no-op."""
from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import owned
from gramtrans.Lib.models import DroppedItemRecord


class _SilentAddList(list):
    """`.Add` no-op: simulates LCM/pythonnet silent collection failure."""

    def Add(self, _item):
        return None


class _FakeGuid:
    def __init__(self, guid: str):
        self.Guid = guid
        self.guid = guid


class _FakeClosedValue(_FakeGuid):
    ClassName = "FsClosedValue"

    def __init__(self, guid: str, feature=None, value=None):
        super().__init__(guid)
        self.FeatureRA = feature
        self.ValueRA = value


class _FakeClosedFeature(_FakeGuid):
    ClassName = "FsClosedFeature"

    def __init__(self, guid: str, values=()):
        super().__init__(guid)
        self.ValuesOC = list(values)


class _FakeSymFeatVal(_FakeGuid):
    ClassName = "FsSymFeatVal"


class _FakeFeatStruc(_FakeGuid):
    ClassName = "FsFeatStruc"

    def __init__(self, guid: str, specs=()):
        super().__init__(guid)
        self.FeatureSpecsOC = _SilentAddList(specs)


class _FakeAllomorph:
    ClassName = "MoAffixAllomorph"

    def __init__(self, guid: str, msenv=None):
        self.Guid = guid
        self.guid = guid
        self.MsEnvFeaturesOA = msenv


class _FakeClosedValueFactory:
    def Create(self, guid=None):
        return _FakeClosedValue(str(guid) if guid is not None else "new-cv")


class _FakeFeatStrucFactory:
    def Create(self, guid=None):
        return _FakeFeatStruc(str(guid) if guid is not None else "new-fs")


class _FakeFeatureSystem:
    def __init__(self, features):
        self.FeaturesOC = list(features)


class _FakeLangProject:
    def __init__(self, features):
        self.MsFeatureSystemOA = _FakeFeatureSystem(features)


class _FakeCache:
    def __init__(self, features):
        self.LangProject = _FakeLangProject(features)


class _FakeTarget:
    def __init__(self, features):
        self.Cache = _FakeCache(features)


def _closed_spec_pair():
    feat = _FakeClosedFeature("feat-869", values=[_FakeSymFeatVal("val-869")])
    val = feat.ValuesOC[0]
    src_cv = _FakeClosedValue("cv-869", feature=feat, value=val)
    src_fs = _FakeFeatStruc("fs-869", specs=[src_cv])
    return feat, val, src_cv, src_fs


def test_msenv_feature_specs_reports_silent_add_no_op(monkeypatch):
    feat, val, _src_cv, src_fs = _closed_spec_pair()
    src_allo = _FakeAllomorph("allo-869", msenv=src_fs)
    new_fs = _FakeFeatStruc("new-fs-869")
    new_allo = _FakeAllomorph("new-allo-869", msenv=new_fs)
    target = _FakeTarget([feat])
    ctx = SimpleNamespace(target_handle=target)
    dropped: list[DroppedItemRecord] = []

    monkeypatch.setattr(
        owned,
        "_get_owned_factory",
        lambda _t, name: (
            _FakeFeatStrucFactory() if "FeatStruc" in name else _FakeClosedValueFactory()
        ),
    )

    owned._reproduce_msenv_features_oa(
        src_allo, new_allo, ctx, tag=None, resolver_cache={}, dropped=dropped,
    )

    assert len(dropped) == 1
    assert dropped[0].field_name == "MsEnvFeaturesOA"
    assert "read-back" in dropped[0].reason.lower()
    assert len(new_fs.FeatureSpecsOC) == 0