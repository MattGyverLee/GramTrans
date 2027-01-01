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


# ---- flexicon raised part-way: complete its structure, never replace it -----

class _FakeComplexValue:
    ClassName = "FsComplexValue"

    def __init__(self, guid, feat_guid, nested):
        self.Guid = self.guid = guid
        self.FeatureRA = _FakeClosedFeature(feat_guid)
        self.ValueOA = _FakeFeatStruc(guid + "-fs", specs=nested)


def _move(specs, existing, features):
    target = _FakeTarget(features=features)
    src = _FakeAffixAllomorph("allo", msenv_features=_FakeFeatStruc("fs", specs=specs))
    new_allo = _FakeNewAffixAllomorph("allo", msenv_features=existing)
    dropped: list = []
    owned.reproduce_moaffix_msenv_data(
        src, new_allo, _FakeCtx(target), "tag", {}, dropped)
    return target, new_allo, dropped


def _feature():
    return _FakeClosedFeature(
        "feat", values=[_FakeSymFeatVal("val-1"), _FakeSymFeatVal("val-2")])


def test_partial_structure_is_completed_in_place():
    existing = _FakeFeatStruc("fs", specs=[_src_spec("cv-1", "feat", "val-1")])
    specs = [_src_spec("cv-1", "feat", "val-1"), _src_spec("cv-2", "feat", "val-2"),
             _src_spec("cv-3", "feat", "gone")]
    target, new_allo, dropped = _move(specs, existing, [_feature()])

    assert new_allo.MsEnvFeaturesOA is existing
    assert target._factories["IFsFeatStrucFactory"].create_calls == []
    assert [s.ValueRA.guid for s in existing.FeatureSpecsOC] == ["val-1", "val-2"]
    assert [d.item_guid for d in dropped] == ["gone"]


def test_empty_shell_is_removed_when_nothing_resolves():
    _t, new_allo, dropped = _move(
        [_src_spec("cv-1", "feat", "gone")], _FakeFeatStruc("fs"), [_feature()])
    assert new_allo.MsEnvFeaturesOA is None
    assert [d.item_guid for d in dropped] == ["gone"]


def test_half_copied_complex_spec_is_not_mistaken_for_a_full_copy():
    nested = [_src_spec("n-1", "feat", "val-1"), _src_spec("n-2", "feat", "gone")]
    existing = _FakeFeatStruc(
        "fs", specs=[_FakeComplexValue("cx", "agr", nested[:1])])
    _t, new_allo, dropped = _move(
        [_FakeComplexValue("cx", "agr", nested)], existing,
        [_FakeClosedFeature("agr"), _feature()])
    assert new_allo.MsEnvFeaturesOA is existing
    # Issue #139: the owned leg completes the complex spec itself; the
    # one lost nested endpoint is reported once, by its own identity.
    assert [d.item_guid for d in dropped] == ["gone"]
    cx_specs = list(existing.FeatureSpecsOC)
    assert len(cx_specs) == 1  # completed in place, never duplicated


def _preview(specs):
    src = _FakeAffixAllomorph("allo", msenv_features=_FakeFeatStruc("fs", specs=specs))
    dropped: list = []
    recs = owned._plan_moaffix_msenv_decisions(
        src, _FakeCtx(_FakeTarget(features=[_FakeClosedFeature("agr"), _feature()])),
        {}, dropped)
    return [r.item_guid for r in recs], [d.item_guid for d in dropped]


def test_preview_links_a_complex_value_present_in_the_target():
    ok = _FakeComplexValue("cx", "agr", [_src_spec("n-1", "feat", "val-1")])
    bad = _FakeComplexValue("cx", "agr", [_src_spec("n-1", "feat", "gone")])
    # Issue #283: records keyed by SPEC guid; #139 partial fidelity:
    # complex spec carried (LINK "cx"), nested endpoint REPORT ("n-1").
    assert _preview([ok]) == (["cx"], [])
    assert _preview([bad]) == (["n-1", "cx"], ["gone"])


def test_flexicon_refusal_does_not_abort_the_entry():
    """FP_ParameterError is a RuntimeError-like class; it must stay local."""
    from types import SimpleNamespace

    from gramtrans.Lib import categories

    def _refuse(*_a, **_k):
        raise RuntimeError("value GUID does not exist in the target project")

    target = SimpleNamespace(
        Allomorphs=SimpleNamespace(ApplySyncableProperties=_refuse))
    categories._apply_msenv_struct(
        target, object(), {"MsEnvFeatures": {}}, "allo")


def test_walk_applies_msenv_apart_from_the_other_properties(monkeypatch):
    """The Form lands and the hung-data legs run although MsEnv is refused."""
    import sys
    import types
    from types import SimpleNamespace

    from gramtrans.Lib import categories, residue

    new_allo = SimpleNamespace(guid="allo", ClassName="MoAffixAllomorph")
    lcm = types.ModuleType("SIL.LCModel")
    lcm.ILexEntry = lcm.IMoAffixAllomorphFactory = lambda o: o
    lcm.IMoStemAllomorphFactory = lambda o: o
    lcm.ICmObject = lambda o: SimpleNamespace(
        Guid=o.guid, ClassName=getattr(o, "ClassName", None))
    monkeypatch.setitem(sys.modules, "SIL.LCModel", lcm)
    monkeypatch.setattr(categories, "_guid_str_from", lambda o: o.guid)
    monkeypatch.setattr(categories, "create_with_guid", lambda *_a: new_allo)
    monkeypatch.setattr(categories, "_apply_reference_fields", lambda *_a, **_k: None)
    monkeypatch.setattr(residue, "apply_residue", lambda *_a, **_k: None)
    hung: list = []
    monkeypatch.setattr(owned, "reproduce_allomorph_hung_data",
                        lambda src, *_a: hung.append(src.guid))

    applied: list = []

    def _apply(_allo, props, **_k):
        if "MsEnvFeatures" in props:
            raise RuntimeError("unresolved value")
        applied.append(props)

    ctx = SimpleNamespace(
        target_handle=SimpleNamespace(
            Cache=SimpleNamespace(DefaultAnalWs=1), GetFactory=lambda i: i,
            Allomorphs=SimpleNamespace(ApplySyncableProperties=_apply)),
        source_handle=SimpleNamespace(Allomorphs=SimpleNamespace(
            GetSyncableProperties=lambda _a: {
                "Form": {"etu": "a"}, "MsEnvFeatures": {}, "MsEnvFeaturesGuid": "fs"})),
        _ws_map=None)
    entry = SimpleNamespace(
        guid="entry", AlternateFormsOS=[],
        LexemeFormOA=SimpleNamespace(guid="allo", ClassName="MoAffixAllomorph"))
    categories._walk_entry_allomorphs(
        entry, SimpleNamespace(LexemeFormOA=None, AlternateFormsOS=[]),
        ctx, None, {}, dropped=[])

    assert applied == [{"Form": {"etu": "a"}}]
    assert hung == ["allo"]


def test_nested_structure_is_read_through_its_cast(monkeypatch):
    """Live, `ValueOA` hides `FeatureSpecsOC` until cast."""
    class _Hidden:
        def __init__(self, real):
            self.real = real

    monkeypatch.setattr(owned, "_cast_ifs_feat_struc",
                        lambda s: getattr(s, "real", s))

    def _cx(*nested):
        spec = _FakeComplexValue("cx", "agr", list(nested))
        spec.ValueOA = _Hidden(spec.ValueOA)
        return spec

    good, gone = _src_spec("n-1", "feat", "val-1"), _src_spec("n-2", "feat", "gone")
    assert _preview([_cx(good)]) == (["cx"], [])  # spec GUID (#283)
    _t, _new, dropped = _move(
        [_cx(good, gone)], _FakeFeatStruc("fs", specs=[_cx(good)]),
        [_FakeClosedFeature("agr"), _feature()])
    assert [d.item_guid for d in dropped] == ["gone"]


def test_lost_structure_type_is_reported():
    """Type absent from target TypesOC: specs land, type reported once."""
    target = _FakeTarget(features=[_feature()])
    fs = _FakeFeatStruc("fs", specs=[_src_spec("cv-1", "feat", "val-1")])
    fs.TypeRA = _FakeClosedFeature("type")
    existing = _FakeFeatStruc("fs")
    existing.TypeRA = None
    dropped: list = []
    owned.reproduce_moaffix_msenv_data(
        _FakeAffixAllomorph("allo", msenv_features=fs),
        _FakeNewAffixAllomorph("allo", msenv_features=existing),
        _FakeCtx(target), "tag", {}, dropped)
    assert len(existing.FeatureSpecsOC) == 1
    assert [d.item_guid for d in dropped] == ["type"]
