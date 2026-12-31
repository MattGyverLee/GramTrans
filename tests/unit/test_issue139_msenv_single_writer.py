"""Issue #139: MsEnvFeaturesOA must have one Move writer per allomorph."""
from __future__ import annotations

import types

import gramtrans.Lib.categories as categories
import gramtrans.Lib.preview as preview
from gramtrans.Lib.models import SkipReason


class _Obj:
    def __init__(self, guid, **attrs):
        self.guid = guid
        for k, v in attrs.items():
            setattr(self, k, v)


class _FakeTarget:
    def __init__(self, registry):
        self._registry = registry

    def get_object_by_guid(self, guid):
        return self._registry.get(guid)


class _TgtAllomorph:
    def __init__(self, guid):
        self.guid = guid
        self.MsEnvFeaturesOA = None


def _plan(bindings):
    return types.SimpleNamespace(
        msa_feat_struc_bindings=bindings,
        identity_remap={},
        msa_owner_entry={},
    )


def test_msenv_binding_skipped_when_allomorph_was_created_this_run(monkeypatch):
    """When `_copy_set` records the allomorph, owned.py already wrote MsEnv."""
    applied = []

    def _boom(*_a, **_kw):
        applied.append(True)
        raise AssertionError("T119 must not wire MsEnvFeaturesOA twice")

    monkeypatch.setattr(categories, "_apply_feat_struc_rows", _boom)
    monkeypatch.setattr(
        categories, "_resolve_feat_struc_binding",
        lambda *a, **k: [("f", "v")])

    key = preview.feat_struc_binding_key("al1", "MsEnvFeaturesOA")
    bindings = {
        key: {
            "owner_guid": "al1",
            "attr": "MsEnvFeaturesOA",
            "struc_guid": "s1",
            "type_guid": "ty1",
            "specs": [{"kind": "closed", "feature": "f", "value": "v"}],
        },
    }
    ctx = types.SimpleNamespace(_copy_set={"al1": _TgtAllomorph("al1")})
    target = _FakeTarget({
        "al1": _TgtAllomorph("al1"),
        "f": _Obj("f"),
        "v": _Obj("v"),
        "ty1": _Obj("ty1"),
    })

    skips = categories._wire_owner_feat_strucs(ctx, target, _plan(bindings))

    assert skips == []
    assert applied == []


def test_stem_msfeatures_still_wires_when_copy_set_has_same_owner():
    """Regression: `_copy_set` must not suppress non-MsEnv attrs."""
    key = preview.feat_struc_binding_key("msa1", "MsFeaturesOA")
    bindings = {
        key: {
            "owner_guid": "msa1",
            "attr": "MsFeaturesOA",
            "struc_guid": "s1",
            "type_guid": "",
            "specs": [{"spec_guid": "cv1", "kind": "closed",
                       "feature": "feat1", "value": "val1"}],
        },
    }

    class _TgtOwner:
        def __init__(self, guid):
            self.guid = guid
            self.MsFeaturesOA = None

    tgt = _TgtOwner("msa1")
    ctx = types.SimpleNamespace(_copy_set={"msa1": tgt})
    target = _FakeTarget({"msa1": tgt, "feat1": _Obj("feat1"), "val1": _Obj("val1")})
    skips = categories._wire_owner_feat_strucs(ctx, target, _plan(bindings))
    assert skips == []
    assert tgt.MsFeaturesOA is not None


def _msenv_binding(owner="al1", specs=None):
    key = preview.feat_struc_binding_key(owner, "MsEnvFeaturesOA")
    return {key: {
        "owner_guid": owner,
        "attr": "MsEnvFeaturesOA",
        "struc_guid": "s1",
        "type_guid": "",
        "specs": specs if specs is not None else [
            {"spec_guid": "cv1", "kind": "closed",
             "feature": "feat1", "value": "val1"}],
    }}


def test_msenv_guard_is_casing_insensitive(monkeypatch):
    """A Deferred-Link payload carrying an upper-case owner GUID must not
    re-enable the dual writer: `_copy_set` keys are lower-cased."""
    applied = []
    monkeypatch.setattr(
        categories, "_apply_feat_struc_rows",
        lambda *a, **k: applied.append(True))
    ctx = types.SimpleNamespace(_copy_set={"al1": _TgtAllomorph("al1")})
    target = _FakeTarget({"AL1": _TgtAllomorph("AL1"),
                          "feat1": _Obj("feat1"), "val1": _Obj("val1")})
    skips = categories._wire_owner_feat_strucs(
        ctx, target, _plan(_msenv_binding(owner="AL1")))
    assert skips == [] and applied == []


def test_created_owner_unresolved_binding_adds_no_duplicate_skip():
    """Created-this-run: owned.py already REPORT_DROPPED the lost value;
    the tail must not add a second Skip for the same loss (#139 reporting
    semantics preserved by partition, not by merging the reporters)."""
    ctx = types.SimpleNamespace(_copy_set={"al1": _TgtAllomorph("al1")})
    # feat1/val1 absent from target: unresolved if the tail ran at all.
    target = _FakeTarget({"al1": _TgtAllomorph("al1")})
    skips = categories._wire_owner_feat_strucs(
        ctx, target, _plan(_msenv_binding()))
    assert skips == []


def test_preexisting_owner_tail_completes_partial_without_duplicating():
    """Pre-existing allomorph with a partial structure (flexicon wrote one
    spec, then refused): the tail is the sole writer and completes it
    without duplicating the spec already present."""
    tgt = _TgtAllomorph("al1")

    class _Spec:
        def __init__(self, guid, feat, val):
            self.guid = guid
            self.FeatureRA = _Obj(feat)
            self.ValueRA = _Obj(val)

    class _Struc:
        guid = "s1"
        TypeRA = None

        def __init__(self, specs):
            self.FeatureSpecsOC = categories._AddList(specs)

    tgt.MsEnvFeaturesOA = _Struc([_Spec("cv1", "feat1", "val1")])
    bindings = _msenv_binding(specs=[
        {"spec_guid": "cv1", "kind": "closed",
         "feature": "feat1", "value": "val1"},
        {"spec_guid": "cv2", "kind": "closed",
         "feature": "feat2", "value": "val2"},
    ])
    ctx = types.SimpleNamespace(_copy_set={})  # not created this run
    target = _FakeTarget({
        "al1": tgt, "feat1": _Obj("feat1"), "val1": _Obj("val1"),
        "feat2": _Obj("feat2"), "val2": _Obj("val2")})
    skips = categories._wire_owner_feat_strucs(ctx, target, _plan(bindings))
    assert skips == []
    pairs = sorted(
        (s.FeatureRA.guid, s.ValueRA.guid)
        for s in tgt.MsEnvFeaturesOA.FeatureSpecsOC)
    assert pairs == [("feat1", "val1"), ("feat2", "val2")]


def test_preexisting_owner_unresolved_endpoint_is_reported():
    """Pre-existing owner, endpoint missing: tail reports a Skip (never
    silent) and writes nothing -- the all-or-nothing deferral."""
    tgt = _TgtAllomorph("al1")
    ctx = types.SimpleNamespace(_copy_set={})
    target = _FakeTarget({"al1": tgt, "feat1": _Obj("feat1")})  # no val1
    skips = categories._wire_owner_feat_strucs(
        ctx, target, _plan(_msenv_binding()))
    assert len(skips) == 1
    assert skips[0].reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert tgt.MsEnvFeaturesOA is None
