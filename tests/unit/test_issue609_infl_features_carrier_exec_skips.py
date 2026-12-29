"""Issue #609: inflection_features_execute_action Carrier B reaches exec_skips."""
from __future__ import annotations

import sys
import types
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    PlannedAction,
    RunContext,
    SkipReason,
    WSMapping,
)


class _FakeOC(list):
    def Add(self, obj) -> None:
        self.append(obj)


class _FakeClosedFeat:
    def __init__(self, guid: str) -> None:
        self.guid = guid.lower()
        self.ValuesOC = ()


class _FakeNewFeat:
    def __init__(self) -> None:
        self.ValuesOC = _FakeOC()


def _run_closed_carrier_failure(monkeypatch, *, dropped, exec_skips, feat_guid: str,
                                carrier_side_effect):
    src_feat = _FakeClosedFeat(feat_guid)
    new_feat = _FakeNewFeat()

    monkeypatch.setattr(
        categories, "_guid_str_from",
        lambda obj: getattr(obj, "guid", "") or "",
    )
    monkeypatch.setattr(categories, "_safe_add_to_owner", lambda *a, **k: None)
    monkeypatch.setattr(categories, "_copy_multistrings_ws_mapped", lambda *a, **k: None)
    monkeypatch.setattr(categories, "_copy_fs_gloss_fields", lambda *a, **k: None)

    closed_factory = SimpleNamespace(
        Create=lambda _g: new_feat,
    )

    class _InflOps:
        def FeatureGetAll(self):
            return [src_feat]

        def GetSyncableProperties(self, _obj):
            # Succeeds: the Carrier B stamp below is this fixture's sole
            # failure. (Raising here forced the multistring fallback,
            # whose syncable-scalar loss is now reported in its own
            # right -- a second record beside the carrier one.)
            return {}

        def ApplySyncableProperties(self, *_a, **_k):
            return None

    feat_sys = SimpleNamespace(FeaturesOC=_FakeOC())
    sl = SimpleNamespace(
        GetService=lambda _cls: closed_factory,
    )
    cache = SimpleNamespace(
        DefaultAnalWs=1,
        LangProject=SimpleNamespace(MsFeatureSystemOA=feat_sys),
        ServiceLocator=sl,
    )
    source = SimpleNamespace(
        InflectionFeatures=_InflOps(),
        WritingSystems=SimpleNamespace(GetAll=lambda: []),
    )
    target = SimpleNamespace(
        Cache=cache,
        InflectionFeatures=_InflOps(),
        WritingSystems=SimpleNamespace(GetAll=lambda: []),
    )

    fake_lcm = types.ModuleType("SIL.LCModel")
    fake_lcm.IFsClosedFeatureFactory = object()
    fake_lcm.IFsClosedFeature = lambda x: x
    fake_lcm.IFsSymFeatValFactory = object()
    fake_lcm.IFsSymFeatVal = lambda x: x
    fake_system = types.ModuleType("System")
    fake_system.Guid = type("G", (), {"Parse": staticmethod(lambda s: s)})
    monkeypatch.setitem(sys.modules, "SIL", types.ModuleType("SIL"))
    monkeypatch.setitem(sys.modules, "SIL.LCModel", fake_lcm)
    monkeypatch.setitem(sys.modules, "System", fake_system)

    ctx = RunContext(
        source_handle=source,
        source_project_name="SrcProj",
        source_project_path="/src",
        target_handle=target,
        target_project_name="TgtProj",
        target_project_path="/tgt",
        run_id="GT-20261222-010000",
        started_at="2026-12-22T01:00:00",
    )
    object.__setattr__(ctx, "_dropped", dropped)
    object.__setattr__(ctx, "_exec_skips", exec_skips)

    monkeypatch.setattr(
        "gramtrans.Lib.residue.apply_carrier_b",
        MagicMock(side_effect=carrier_side_effect),
    )
    action = PlannedAction(
        category=GrammarCategory.INFLECTION_FEATURES,
        source_guid=feat_guid,
        intended_target_guid=feat_guid,
        summary="t",
    )
    categories.inflection_features_execute_action(
        action, ctx, WSMapping(entries=()), "tag",
    )


def test_infl_feature_carrier_b_reaches_exec_skips_when_dropped_none(monkeypatch):
    exec_skips: list = []
    feat_guid = str(uuid.uuid4()).lower()
    _run_closed_carrier_failure(
        monkeypatch,
        dropped=None,
        exec_skips=exec_skips,
        feat_guid=feat_guid,
        carrier_side_effect=RuntimeError("stamp failed"),
    )
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.INFLECTION_FEATURES
    assert skip.source_guid == feat_guid
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "ImportResidue" in skip.detail
    assert "stamp failed" in skip.detail


def test_infl_feature_carrier_b_reaches_dropped_when_wired(monkeypatch):
    dropped: list[DroppedItemRecord] = []
    exec_skips: list = []
    feat_guid = str(uuid.uuid4()).lower()
    _run_closed_carrier_failure(
        monkeypatch,
        dropped=dropped,
        exec_skips=exec_skips,
        feat_guid=feat_guid,
        carrier_side_effect=ValueError("no desc"),
    )
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "ImportResidue"
    assert rec.owner_kind == "IFsClosedFeature"
    assert "Carrier B residue stamp failed" in rec.reason
    assert len(exec_skips) == 0