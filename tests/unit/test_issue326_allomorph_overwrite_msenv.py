"""Issue #326: allomorph overwrite/create must not let MsEnv abort ApplySyncable."""

from types import SimpleNamespace

from gramtrans.Lib import categories


def test_msenv_is_applied_separately_so_form_props_survive_refusal():
    calls: list = []

    def _apply(_allo, props, **_k):
        calls.append(dict(props))
        if "MsEnvFeatures" in props:
            raise RuntimeError("FP_ParameterError")

    msenv_calls: list = []

    def _msenv(_target, _allo, props, src_guid):
        msenv_calls.append((dict(props), src_guid))

    tgt = SimpleNamespace(
        Allomorphs=SimpleNamespace(ApplySyncableProperties=_apply))
    orig = categories._apply_msenv_struct
    categories._apply_msenv_struct = _msenv
    try:
        categories._apply_allomorph_syncable_props_split_msenv(
            tgt, object(),
            {"Form": "x", "MsEnvFeatures": {"bad": 1}, "MsEnvFeaturesGuid": "g"},
            "allo-guid")
    finally:
        categories._apply_msenv_struct = orig
    assert calls == [{"Form": "x"}]
    assert msenv_calls == [(
        {"MsEnvFeatures": {"bad": 1}, "MsEnvFeaturesGuid": "g"}, "allo-guid")]