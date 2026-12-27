"""Issue #442: PhNCFeatures partial spec loss must reach exec_skips."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from gramtrans.Lib import categories
from gramtrans.Lib.models import GrammarCategory, SkipReason

from test_categories_phonology import (
    WSM,
    _FakeFeatStrucForExecute,
    _FakeNCFeaturesSrc,
    _build_nc_features_execute_context,
    _ctx,
    _fake_sys_guid,
    _restore_lcm,
    _restore_sys_guid,
    _stub_lcm_nc_imports,
)


def test_nc_execute_partial_spec_loss_appends_skip_when_only_exec_skips_wired(monkeypatch):
    """Create-time partial FeaturesOA loss is visible on RunReport.extra_skips."""
    # Isolate partial-spec reporting: Carrier B stamping succeeds here
    # (its failure reporting is covered by test_issue581_*; the bare
    # "test-tag" string would otherwise fail apply_carrier_b, #581).
    monkeypatch.setattr("gramtrans.Lib.residue.apply_carrier_b", lambda *a, **k: True)
    src_nc = _FakeNCFeaturesSrc(
        "nc-partial-442",
        features_oa=_FakeFeatStrucForExecute(spec_count=3),
    )
    source, target, tgt_nc = _build_nc_features_execute_context(
        src_nc, apply_sets_features_oa=True,
    )

    def _partial_apply(item, props, ws_map=None):
        item.FeaturesOA = _FakeFeatStrucForExecute(spec_count=1)

    target.NaturalClasses.ApplySyncableProperties.side_effect = _partial_apply

    action = MagicMock()
    action.source_guid = "nc-partial-442"
    ctx = _ctx(source, target)
    exec_skips: list = []
    object.__setattr__(ctx, "_exec_skips", exec_skips)

    orig_sys = _fake_sys_guid(None)
    orig_lcm, _ = _stub_lcm_nc_imports(None)
    try:
        result = categories.natural_classes_execute_action(action, ctx, WSM, "test-tag")
    finally:
        _restore_sys_guid(orig_sys)
        _restore_lcm(orig_lcm)

    assert result is tgt_nc
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.NATURAL_CLASSES
    assert skip.source_guid == "nc-partial-442"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "partial feature-structure loss" in skip.detail


def test_nc_execute_partial_spec_loss_appends_dropped_when_dropped_wired(monkeypatch):
    monkeypatch.setattr("gramtrans.Lib.residue.apply_carrier_b", lambda *a, **k: True)
    src_nc = _FakeNCFeaturesSrc(
        "nc-partial-442b",
        features_oa=_FakeFeatStrucForExecute(spec_count=2),
    )
    source, target, tgt_nc = _build_nc_features_execute_context(
        src_nc, apply_sets_features_oa=True,
    )

    def _partial_apply(item, props, ws_map=None):
        item.FeaturesOA = _FakeFeatStrucForExecute(spec_count=1)

    target.NaturalClasses.ApplySyncableProperties.side_effect = _partial_apply

    action = MagicMock()
    action.source_guid = "nc-partial-442b"
    ctx = _ctx(source, target)
    dropped: list = []
    object.__setattr__(ctx, "_dropped", dropped)
    exec_skips: list = []
    object.__setattr__(ctx, "_exec_skips", exec_skips)

    orig_sys = _fake_sys_guid(None)
    orig_lcm, _ = _stub_lcm_nc_imports(None)
    try:
        categories.natural_classes_execute_action(action, ctx, WSM, "test-tag")
    finally:
        _restore_sys_guid(orig_sys)
        _restore_lcm(orig_lcm)

    assert len(dropped) == 1
    assert dropped[0].field_name == "FeaturesOA.FeatureSpecsOC"
    assert exec_skips == []