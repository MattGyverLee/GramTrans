"""Issue #384: FeaturesRS.Add failures must not vanish without a drop sink."""
from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    RunContext,
    SkipReason,
    WSMapping,
)

from test_categories_feature_struct_types import (
    _DEFN_GUID_RESOLVED,
    _TYPE_GUID,
    _FakeAddTrackingList,
    _FakeDefn,
    _FakeFactory,
    _FakeFeatureSystem,
    _FakeFeatureSystemExec,
    _FakeNewFeatStrucType,
    _FakeServiceLocator,
    _FakeSrcFeatStrucType,
    _FakeSrcProject,
    _FakeTgtProject,
    _action,
    _patch_lcm,
)


class _RaisingFeaturesRS(_FakeAddTrackingList):
    def Add(self, obj) -> None:  # noqa: D102
        raise RuntimeError("FeaturesRS.Add blocked")


def _ctx_with_exec_skips_only(source, target) -> RunContext:
    ctx = RunContext(
        source_handle=source,
        source_project_name="SrcProj",
        source_project_path="/src",
        target_handle=target,
        target_project_name="TgtProj",
        target_project_path="/tgt",
        run_id="GT-20261218-040000",
        started_at="2026-12-18T04:00:00",
    )
    object.__setattr__(ctx, "_exec_skips", [])
    return ctx


def test_ms_struct_type_add_failure_emits_exec_skip_when_no_drop_collector(
    _patch_lcm,
) -> None:
    src_defn = _FakeDefn(_DEFN_GUID_RESOLVED)
    src_type = _FakeSrcFeatStrucType(guid=_TYPE_GUID, members=(src_defn,))
    src_proj = _FakeSrcProject(_FakeFeatureSystem(types_oc=(src_type,)))

    tgt_defn = _FakeDefn(_DEFN_GUID_RESOLVED)
    new_type = _FakeNewFeatStrucType()
    new_type.FeaturesRS = _RaisingFeaturesRS()
    factory = _FakeFactory(new_type)
    fake_lcm = _patch_lcm
    sl = _FakeServiceLocator({id(fake_lcm.IFsFeatStrucTypeFactory): factory})
    feat_sys = _FakeFeatureSystemExec(features_oc=(tgt_defn,))
    tgt_proj = _FakeTgtProject(feat_sys, sl)

    ctx = _ctx_with_exec_skips_only(src_proj, tgt_proj)
    result = categories.feature_struct_types_execute_action(
        _action(_TYPE_GUID), ctx, WSMapping(), tag=None,
    )

    assert result is new_type
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category == GrammarCategory.FEATURE_STRUCT_TYPES
    assert skip.source_guid == _TYPE_GUID
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "FeaturesRS.Add() failed" in skip.detail


def test_record_features_rs_add_failure_drop_collector_unchanged() -> None:
    ctx = SimpleNamespace(
        _dropped=[],
        _exec_skips=[],
    )
    categories._record_features_rs_add_failure(
        ctx,
        type_guid="type-1",
        type_label="T",
        member_guid="mem-1",
        member_label="M",
        exc=RuntimeError("boom"),
        category=GrammarCategory.PHON_FEAT_TYPES,
    )
    assert len(ctx._dropped) == 1
    assert isinstance(ctx._dropped[0], DroppedItemRecord)
    assert ctx._dropped[0].field_name == "FeaturesRS"
    assert ctx._exec_skips == []