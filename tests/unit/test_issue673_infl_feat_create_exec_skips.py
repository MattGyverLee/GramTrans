"""Issue #673: inflection feature factory.Create failure reaches exec_skips."""
from __future__ import annotations

import sys
import types

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    ActionOutcome,
    GrammarCategory,
    RunContext,
    SkipReason,
    WSMapping,
)


class _Coll(list):
    def Add(self, o):
        self.append(o)


class _Feat:
    def __init__(self, guid: str, class_name: str = "FsClosedFeature"):
        self.guid = guid
        self.ClassName = class_name
        self.ValuesOC = []


class _InflOps:
    def FeatureGetAll(self):
        return self._feats

    def __init__(self, feats):
        self._feats = list(feats)

    def GetSyncableProperties(self, _feat):
        return {}

    def ApplySyncableProperties(self, *_a, **_k):
        return None


class _Factory:
    def Create(self, _guid):
        raise RuntimeError("duplicate guid collision")


def test_closed_feature_create_failure_sinks_to_exec_skips(monkeypatch):
    fake_lcm = types.ModuleType("SIL.LCModel")
    fake_lcm.IFsClosedFeatureFactory = object
    fake_lcm.IFsClosedFeature = lambda o: o
    fake_lcm.IFsSymFeatValFactory = object
    fake_lcm.IFsSymFeatVal = lambda o: o
    sys.modules.setdefault("SIL", types.ModuleType("SIL"))
    monkeypatch.setitem(sys.modules, "SIL.LCModel", fake_lcm)
    fake_system = types.ModuleType("System")
    fake_system.Guid = type("G", (), {"Parse": staticmethod(lambda s: s)})
    monkeypatch.setitem(sys.modules, "System", fake_system)

    feat_guid = "feat-create-fail-673"
    src_feat = _Feat(feat_guid)
    src = types.SimpleNamespace(InflectionFeatures=_InflOps([src_feat]))
    features_oc = _Coll()
    cache = types.SimpleNamespace(
        DefaultAnalWs="en",
        ServiceLocator=types.SimpleNamespace(
            GetService=lambda _iface: _Factory(),
        ),
        LangProject=types.SimpleNamespace(
            MsFeatureSystemOA=types.SimpleNamespace(FeaturesOC=features_oc),
        ),
    )
    tgt = types.SimpleNamespace(Cache=cache, InflectionFeatures=src.InflectionFeatures)
    exec_skips = []
    ctx = RunContext(
        source_handle=src,
        source_project_name="Src",
        source_project_path="/s",
        target_handle=tgt,
        target_project_name="Tgt",
        target_project_path="/t",
        run_id="GT-673",
        started_at="2026-12-24T03:00:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)

    monkeypatch.setattr(categories, "_guid_str_from", lambda o: str(o.guid).lower())
    monkeypatch.setattr(categories, "_ws_map_dict", lambda _m: {})
    monkeypatch.setattr(categories, "_copy_multistrings_ws_mapped", lambda *a, **k: None)
    monkeypatch.setattr(categories, "_copy_fs_gloss_fields", lambda *a, **k: None)

    action = types.SimpleNamespace(
        category=GrammarCategory.INFLECTION_FEATURES,
        source_guid=feat_guid,
    )
    result = categories.inflection_features_execute_action(
        action, ctx, WSMapping(), None,
    )

    assert isinstance(result, ActionOutcome)
    assert result.skipped
    assert result.recorded is True
    assert len(exec_skips) == 1
    assert exec_skips[0].category == GrammarCategory.INFLECTION_FEATURES
    assert exec_skips[0].source_guid == feat_guid
    assert exec_skips[0].reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "IFsClosedFeatureFactory" in exec_skips[0].detail
    assert len(features_oc) == 0