"""Issue #440: PhNCFeatures guard must reach exec_skips without drop collector."""
from __future__ import annotations

from gramtrans.Lib import categories
from gramtrans.Lib.models import GrammarCategory, SkipReason

from test_categories_phonology import (
    _FakeNCFeaturesSrc,
    _FakeTgtNCForGuard,
    _ctx,
    _project,
)


def test_guard_nc_features_null_shell_appends_skip_when_only_exec_skips_wired():
    src_nc = _FakeNCFeaturesSrc("nc-guard-440")
    src = _project(NaturalClasses=[src_nc])
    tgt = _project(NaturalClasses=[_FakeTgtNCForGuard("nc-guard-440", None)])
    ctx = _ctx(src, tgt)
    object.__setattr__(ctx, "_nc_features_guids", ["nc-guard-440"])
    exec_skips: list = []
    object.__setattr__(ctx, "_exec_skips", exec_skips)

    result = categories._guard_nc_features_transferred(ctx, tgt, "test-tag")

    assert result == []
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.NATURAL_CLASSES
    assert sk.source_guid == "nc-guard-440"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "FeaturesOA" in sk.detail
    assert "empty shell" in sk.detail


def test_guard_nc_features_partial_spec_loss_appends_skip_when_only_exec_skips_wired():
    from test_categories_phonology import _FakeFeatStrucForExecute

    src_nc = _FakeNCFeaturesSrc("nc-guard-440b")
    src = _project(NaturalClasses=[src_nc])
    tgt = _project(NaturalClasses=[
        _FakeTgtNCForGuard("nc-guard-440b", _FakeFeatStrucForExecute(spec_count=0)),
    ])
    ctx = _ctx(src, tgt)
    object.__setattr__(ctx, "_nc_features_guids", ["nc-guard-440b"])
    exec_skips: list = []
    object.__setattr__(ctx, "_exec_skips", exec_skips)

    result = categories._guard_nc_features_transferred(ctx, tgt, "test-tag")

    assert result == []
    assert len(exec_skips) == 1
    assert "FeatureSpecsOC" in exec_skips[0].detail
    assert "partial feature-structure" in exec_skips[0].detail