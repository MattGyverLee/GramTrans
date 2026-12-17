"""Issue #323: exception-feature lookup must cast IFsClosedFeature for ValuesOC."""

from types import SimpleNamespace

from gramtrans.Lib import categories, owned
from gramtrans.Lib.models import (
    GrammarCategory, PlannedAction, RunContext, WSMapping,
)


class _HiddenValuesFeature:
    def __init__(self, real):
        self._real = real
        self.guid = real.guid

    def __getattr__(self, name):
        if name == "ValuesOC":
            raise AttributeError(name)
        return getattr(self._real, name)


def test_execute_finds_value_through_closed_feature_cast(monkeypatch):
    val = SimpleNamespace(guid="val-guid", Guid="val-guid")
    real_feat = SimpleNamespace(
        guid="feat", ValuesOC=[val],
    )
    hidden = _HiddenValuesFeature(real_feat)
    feat_system = SimpleNamespace(FeaturesOC=[hidden])
    pos = SimpleNamespace(guid="pos-guid", ExceptionFeaturesOC=[])
    target = SimpleNamespace(
        Cache=SimpleNamespace(
            LangProject=SimpleNamespace(MsFeatureSystemOA=feat_system)),
        POS=SimpleNamespace(GetAll=lambda **_k: [pos]),
    )
    source = SimpleNamespace(name="source")
    ctx = RunContext(
        source_handle=source,
        source_project_name="S",
        source_project_path="/s",
        target_handle=target,
        target_project_name="T",
        target_project_path="/t",
        run_id="GT-20260620-010000",
        started_at="2026-06-20T01:00:00",
    )
    monkeypatch.setattr(owned, "_cast_ifs_closed_feature",
                        lambda f: f._real if isinstance(f, _HiddenValuesFeature) else f)
    monkeypatch.setattr(categories, "_target_pos_for_source_guid",
                        lambda *_a, **_k: pos)
    monkeypatch.setattr(categories, "_try_add_exception_features_oc_member",
                        lambda *_a, **_k: True)
    action = PlannedAction(
        category=GrammarCategory.EXCEPTION_FEATURES,
        source_guid="pos-guid::val-guid",
        intended_target_guid="",
        summary="",
    )
    out = categories.exception_features_execute_action(
        action, ctx, WSMapping(), None)
    assert out is val