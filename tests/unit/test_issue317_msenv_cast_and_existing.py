"""Issue #317: MsEnv values resolve live (needs the IFsClosedFeature cast), and
the leg leaves a structure flexicon already wrote untouched."""

from gramtrans.Lib import owned

from test_028_msenv_feature_struct import (
    _FakeAffixAllomorph, _FakeClosedFeature, _FakeCtx, _FakeFeatStruc,
    _FakeNewAffixAllomorph, _FakeSymFeatVal, _FakeTarget, _src_spec,
)


class _HiddenValues:
    """Live-shaped FeaturesOC item: `ValuesOC` is invisible until cast."""

    def __init__(self, real):
        self._real = real
        self.guid = real.guid

    def __getattr__(self, name):
        if name == "ValuesOC":
            raise AttributeError(name)
        return getattr(self._real, name)


def _hidden_target():
    real = _FakeClosedFeature("feat", values=[_FakeSymFeatVal("val-1")])
    return _FakeTarget(features=[_HiddenValues(real)]), real


def test_value_resolves_only_through_the_cast(monkeypatch):
    target, real = _hidden_target()
    monkeypatch.setattr(owned, "_cast_ifs_closed_feature",
                        lambda f: f._real if isinstance(f, _HiddenValues) else f)
    feat, val = owned._resolve_msenv_closed_value(
        target, _FakeClosedFeature("feat"), _FakeSymFeatVal("val-1"))
    assert feat.guid == "feat" and val.guid == "val-1"


def test_no_drop_and_no_rewrite_when_flexicon_already_wrote_it(monkeypatch):
    target, _ = _hidden_target()
    monkeypatch.setattr(owned, "_cast_ifs_closed_feature",
                        lambda f: f._real if isinstance(f, _HiddenValues) else f)
    src = _FakeAffixAllomorph("allo", msenv_features=_FakeFeatStruc(
        "fs", specs=[_src_spec("cv-1", "feat", "val-1")]))
    existing = _FakeFeatStruc("fs", specs=[_src_spec("cv-1", "feat", "val-1")])
    new_allo = _FakeNewAffixAllomorph("allo", msenv_features=existing)
    dropped: list = []
    owned.reproduce_moaffix_msenv_data(
        src, new_allo, _FakeCtx(target), "tag", {}, dropped)
    assert dropped == []
    assert new_allo.MsEnvFeaturesOA is existing
    assert target._factories["IFsFeatStrucFactory"].create_calls == []
