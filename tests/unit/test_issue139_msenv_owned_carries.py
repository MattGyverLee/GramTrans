"""Issue #139: the owned create leg carries complex specs + TypeRA, so
flexicon's create-path leg is deleted (single writer, single reporter).

Offline fakes only; the live census
(`python -m gramtrans.msenv_census_cli`) remains Matthew's gate.
"""
from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import categories, owned, preview
from gramtrans.msenv_census_cli import census_msenv, diff_msenv

from test_028_msenv_feature_struct import (
    _FakeAffixAllomorph,
    _FakeClosedFeature,
    _FakeComplexValue,
    _FakeCtx,
    _FakeFeatStruc,
    _FakeFeatStrucType,
    _FakeNewAffixAllomorph,
    _FakeSymFeatVal,
    _FakeTarget,
    _src_spec,
)


def _features():
    return [
        _FakeClosedFeature("feat", values=[_FakeSymFeatVal("val-1")]),
        _FakeClosedFeature("agr"),
    ]


def _complex_spec(nested_specs, nested_type=None):
    nested = _FakeFeatStruc("cx-fs", specs=nested_specs,
                            type_ra=nested_type)
    return _FakeComplexValue(
        "cx", feature=_FakeClosedFeature("agr"), nested=nested)


def _world(specs, type_ra=None, types=()):
    target = _FakeTarget(features=_features(), types=list(types))
    src_fs = _FakeFeatStruc("fs", specs=specs, type_ra=type_ra)
    src = _FakeAffixAllomorph("allo", msenv_features=src_fs)
    new = _FakeNewAffixAllomorph("allo")
    return target, src, new


def _move(target, src, new):
    dropped: list = []
    owned.reproduce_moaffix_msenv_data(
        src, new, _FakeCtx(target), "tag", {}, dropped)
    return dropped


def _preview_drops(target, src):
    dropped: list = []
    recs = owned._plan_moaffix_msenv_decisions(
        src, _FakeCtx(target), {}, dropped)
    return [r.item_guid for r in recs], [d.item_guid for d in dropped]


def test_owned_leg_carries_complex_closed_and_types_no_drops():
    tgt_type = _FakeFeatStrucType("type-1")
    tgt_nested_type = _FakeFeatStrucType("ntype-1")
    specs = [
        _src_spec("cv-1", "feat", "val-1"),
        _complex_spec([_src_spec("n-1", "feat", "val-1")],
                      nested_type=_FakeFeatStrucType("ntype-1")),
    ]
    target, src, new = _world(
        specs, type_ra=_FakeFeatStrucType("type-1"),
        types=[tgt_type, tgt_nested_type])
    assert _move(target, src, new) == []
    fs = new.MsEnvFeaturesOA
    assert fs is not None and fs.guid == "fs"
    assert fs.TypeRA is tgt_type
    closed, complex_ = list(fs.FeatureSpecsOC)
    assert (closed.guid, closed.ValueRA.guid) == ("cv-1", "val-1")
    assert complex_.guid == "cx" and complex_.FeatureRA.guid == "agr"
    assert complex_.ValueOA.guid == "cx-fs"
    assert complex_.ValueOA.TypeRA is tgt_nested_type
    assert [s.ValueRA.guid for s in complex_.ValueOA.FeatureSpecsOC] == ["val-1"]
    # Preview parity: LINK per top-level spec, no drops.
    assert _preview_drops(target, src) == (["cx", "cv-1"], [])  # spec GUIDs (#283)


def test_complex_feature_unresolved_reports_once_closed_still_lands():
    specs = [
        _src_spec("cv-1", "feat", "val-1"),
        _FakeComplexValue(
            "cx", feature=_FakeClosedFeature("missing-feat"),
            nested=_FakeFeatStruc(
                "cx-fs", specs=[_src_spec("n-1", "feat", "gone")])),
    ]
    target, src, new = _world(specs)
    dropped = _move(target, src, new)
    # One report for the complex spec; its nested endpoint is NOT
    # separately reported (no duplicate), the closed spec landed.
    assert [d.item_guid for d in dropped] == ["missing-feat"]
    assert [s.guid for s in new.MsEnvFeaturesOA.FeatureSpecsOC] == ["cv-1"]
    assert _preview_drops(target, src) == (["cx", "cv-1"], ["missing-feat"])  # cx REPORT (#283)


def test_nested_unresolved_carried_partial_one_drop_preview_parity():
    specs = [_complex_spec([_src_spec("n-1", "feat", "val-1"),
                            _src_spec("n-2", "feat", "gone")])]
    target, src, new = _world(specs)
    dropped = _move(target, src, new)
    assert [d.item_guid for d in dropped] == ["gone"]
    cx = list(new.MsEnvFeaturesOA.FeatureSpecsOC)[0]
    assert [s.ValueRA.guid for s in cx.ValueOA.FeatureSpecsOC] == ["val-1"]
    assert _preview_drops(target, src) == (["n-2", "cx"], ["gone"])  # spec GUIDs (#283)


def test_type_unresolved_specs_land_type_reported_once():
    specs = [_src_spec("cv-1", "feat", "val-1")]
    target, src, new = _world(specs, type_ra=_FakeFeatStrucType("type-x"))
    dropped = _move(target, src, new)
    assert [d.item_guid for d in dropped] == ["type-x"]
    assert len(new.MsEnvFeaturesOA.FeatureSpecsOC) == 1
    assert new.MsEnvFeaturesOA.TypeRA is None
    assert _preview_drops(target, src) == (["cv-1"], ["type-x"])  # spec GUID (#283)


def test_nothing_resolves_no_structure_each_loss_once():
    specs = [_src_spec("cv-1", "feat", "gone")]
    target, src, new = _world(specs, type_ra=_FakeFeatStrucType("type-x"))
    dropped = _move(target, src, new)
    assert new.MsEnvFeaturesOA is None
    assert [d.item_guid for d in dropped] == ["gone", "type-x"]
    assert _preview_drops(target, src) == (["cv-1"], ["gone", "type-x"])  # REPORT record (#283)


def test_create_path_never_applies_msenv_props_via_flexicon(monkeypatch):
    """The deleted leg: `_walk_entry_allomorphs` strips MsEnv props and
    never calls flexicon's MsEnv write; the owned leg is sole writer."""
    import sys
    import types

    from gramtrans.Lib import residue

    new_allo = SimpleNamespace(guid="allo", ClassName="MoAffixAllomorph")
    lcm = types.ModuleType("SIL.LCModel")
    lcm.ILexEntry = lcm.IMoAffixAllomorphFactory = lambda o: o
    lcm.IMoStemAllomorphFactory = lambda o: o
    lcm.ICmObject = lambda o: SimpleNamespace(
        Guid=o.guid, ClassName=getattr(o, "ClassName", None))
    monkeypatch.setitem(sys.modules, "SIL.LCModel", lcm)
    monkeypatch.setattr(categories, "_guid_str_from", lambda o: o.guid)
    monkeypatch.setattr(categories, "create_with_guid", lambda *_a: new_allo)
    monkeypatch.setattr(categories, "_apply_reference_fields",
                        lambda *_a, **_k: None)
    monkeypatch.setattr(residue, "apply_residue", lambda *_a, **_k: None)
    monkeypatch.setattr(
        categories, "_apply_msenv_struct",
        lambda *_a, **_k: (_ for _ in ()).throw(
            AssertionError("flexicon create-path MsEnv leg must be gone")))
    hung: list = []
    monkeypatch.setattr(owned, "reproduce_allomorph_hung_data",
                        lambda src, *_a: hung.append(src.guid))
    applied: list = []
    ctx = SimpleNamespace(
        target_handle=SimpleNamespace(
            Cache=SimpleNamespace(DefaultAnalWs=1), GetFactory=lambda i: i,
            Allomorphs=SimpleNamespace(
                ApplySyncableProperties=lambda _a, props, **_k:
                applied.append(props))),
        source_handle=SimpleNamespace(Allomorphs=SimpleNamespace(
            GetSyncableProperties=lambda _a: {
                "Form": {"etu": "a"}, "MsEnvFeatures": {},
                "MsEnvFeaturesGuid": "fs"})),
        _ws_map=None)
    entry = SimpleNamespace(
        guid="entry", AlternateFormsOS=[],
        LexemeFormOA=SimpleNamespace(guid="allo",
                                     ClassName="MoAffixAllomorph"))
    categories._walk_entry_allomorphs(
        entry, SimpleNamespace(LexemeFormOA=None, AlternateFormsOS=[]),
        ctx, None, {}, dropped=[])
    assert applied == [{"Form": {"etu": "a"}}]
    assert hung == ["allo"]


def test_reporting_parity_owned_drop_names_same_endpoint_as_tail_skip():
    """Created path: owned REPORT_DROPPED names the lost value; the tail
    (pre-existing path) Skip names the same endpoint; created-owner tail
    adds nothing (no duplicate, no lost report)."""
    specs = [_src_spec("cv-1", "feat", "gone")]
    target, src, new = _world(specs)
    dropped = _move(target, src, new)
    assert [d.item_guid for d in dropped] == ["gone"]

    key = preview.feat_struc_binding_key("allo", "MsEnvFeaturesOA")
    bindings = {key: {
        "owner_guid": "allo", "attr": "MsEnvFeaturesOA",
        "struc_guid": "fs", "type_guid": "",
        "specs": [{"spec_guid": "cv-1", "kind": "closed",
                   "feature": "feat", "value": "gone"}]}}
    plan = SimpleNamespace(msa_feat_struc_bindings=bindings,
                           identity_remap={}, msa_owner_entry={})

    class _Tgt:
        guid = "allo"
        MsEnvFeaturesOA = None

        def get_object_by_guid(self, guid):
            return {"allo": self, "feat": SimpleNamespace(guid="feat")}.get(guid)

    tgt = _Tgt()
    # Pre-existing: tail is writer/reporter, Skip names the same value.
    skips = categories._wire_owner_feat_strucs(
        SimpleNamespace(_copy_set={}), tgt, plan)
    assert len(skips) == 1 and "gone" in skips[0].detail
    # Created this run: tail silent -- owned drop above is the one report.
    skips = categories._wire_owner_feat_strucs(
        SimpleNamespace(_copy_set={"allo": tgt}), tgt, plan)
    assert skips == []


def test_msenv_census_counts_and_diff():
    def proj(structure):
        allo = _FakeAffixAllomorph("allo", msenv_features=structure)
        entry = SimpleNamespace(guid="e", AlternateFormsOS=[],
                                LexemeFormOA=allo)
        lp = SimpleNamespace(LexDbOA=SimpleNamespace(Entries=[entry]))
        return SimpleNamespace(Cache=SimpleNamespace(LangProject=lp))

    src_fs = _FakeFeatStruc(
        "fs", specs=[_src_spec("cv-1", "feat", "val-1"),
                     _complex_spec([_src_spec("n-1", "feat", "val-1")])],
        type_ra=_FakeFeatStrucType("type-1"))
    dst_fs = _FakeFeatStruc(
        "fs", specs=[_src_spec("cv-1", "feat", "val-1")])
    src_census = census_msenv(proj(src_fs))
    assert src_census["_counts"] == {
        "owners_with_structure": 1, "typed_structures": 1,
        "closed_specs": 2, "complex_specs": 1}
    report = diff_msenv(src_census, census_msenv(proj(dst_fs)))
    assert report["owners_with_gaps"] == 1
    gap = report["gaps"]["allo"]
    assert gap["missing_type"] == "type-1"
    assert ["complex", "agr", ""] in gap["missing_specs"]
    assert diff_msenv(src_census, src_census)["owners_with_gaps"] == 0
