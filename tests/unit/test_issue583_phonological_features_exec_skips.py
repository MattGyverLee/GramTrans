"""Issue #583: phonological_features_execute_action failures reach exec_skips."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    PlannedAction,
    SkipReason,
    WSMapping,
)


class _FakeFeat:
    def __init__(self, feat_guid: str) -> None:
        self.guid = feat_guid.lower()


def _run_execute(monkeypatch, *, dropped, ctx_overrides, feat_guid: str,
                 phon_ops, carrier_side_effect):
    monkeypatch.setattr(categories, "_guid_str_from",
                        lambda obj: getattr(obj, "guid", ""))
    new_feat = SimpleNamespace()

    class _FeaturesOC:
        pass

    class _PhFeatureSystem:
        FeaturesOC = _FeaturesOC()

    class _LangProject:
        PhFeatureSystemOA = _PhFeatureSystem()

    class _Cache:
        DefaultAnalWs = 1
        LangProject = _LangProject()

    monkeypatch.setattr(
        categories, "_create_with_guid",
        lambda *_a, **_k: (new_feat, False),
    )
    monkeypatch.setattr(categories, "_copy_fs_gloss_fields", lambda *_a, **_k: None)
    monkeypatch.setattr(categories, "_ws_map_dict", lambda _m: {})
    monkeypatch.setattr(
        "gramtrans.Lib.residue.apply_carrier_b",
        MagicMock(side_effect=carrier_side_effect),
    )

    source = type("S", (), {"PhonFeatures": phon_ops})()
    target = type("T", (), {"Cache": _Cache(), "PhonFeatures": phon_ops})()
    ctx = SimpleNamespace(
        source_handle=source,
        target_handle=target,
        _dropped=dropped,
        **ctx_overrides,
    )
    action = PlannedAction(
        category=GrammarCategory.PHONOLOGICAL_FEATURES,
        source_guid=feat_guid,
        intended_target_guid=feat_guid,
        summary="t",
    )
    lcm_mock = MagicMock()
    with patch.dict("sys.modules", {"SIL": lcm_mock, "SIL.LCModel": lcm_mock}):
        categories.phonological_features_execute_action(
            action, ctx, WSMapping(entries=()), "tag",
        )


def _phon_ops_for(guid: str, *, sync_raise: Exception | None):
    src_feat = _FakeFeat(guid)

    class _PhonFeatures:
        def GetAll(self):
            return [src_feat]

        def GetSyncableProperties(self, _obj):
            if sync_raise is not None:
                raise sync_raise
            return {}

        def ApplySyncableProperties(self, *_a, **_k):
            return None

    return _PhonFeatures()


def test_phon_feat_sync_failure_reaches_exec_skips_when_dropped_none(monkeypatch):
    feat_guid = "phon-feat-sync-1"
    ctx_overrides = {"_exec_skips": []}
    ops = _phon_ops_for(feat_guid, sync_raise=AttributeError("PhonFeatures sync missing"))
    _run_execute(
        monkeypatch, dropped=None, ctx_overrides=ctx_overrides, feat_guid=feat_guid,
        phon_ops=ops, carrier_side_effect=None,
    )
    exec_skips = ctx_overrides["_exec_skips"]
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.PHONOLOGICAL_FEATURES
    assert skip.source_guid == feat_guid
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "SyncableProperties" in skip.detail
    assert "PhonFeatures sync missing" in skip.detail


def test_phon_feat_sync_failure_still_uses_dropped_list(monkeypatch):
    feat_guid = "phon-feat-sync-2"
    dropped: list = []
    ops = _phon_ops_for(feat_guid, sync_raise=RuntimeError("apply failed"))
    _run_execute(
        monkeypatch, dropped=dropped, ctx_overrides={}, feat_guid=feat_guid,
        phon_ops=ops, carrier_side_effect=None,
    )
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "SyncableProperties"
    assert rec.owner_kind == "FsClosedFeature"
    assert "PhonFeatures sync failed" in rec.reason


def test_carrier_b_failure_reaches_exec_skips_when_dropped_none(monkeypatch):
    feat_guid = "phon-feat-carrier-1"
    ctx_overrides = {"_exec_skips": []}
    ops = _phon_ops_for(feat_guid, sync_raise=None)
    _run_execute(
        monkeypatch, dropped=None, ctx_overrides=ctx_overrides, feat_guid=feat_guid,
        phon_ops=ops, carrier_side_effect=RuntimeError("stamp failed"),
    )
    exec_skips = ctx_overrides["_exec_skips"]
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.PHONOLOGICAL_FEATURES
    assert skip.source_guid == feat_guid
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "ImportResidue" in skip.detail
    assert "Carrier B" in skip.detail


def test_carrier_b_failure_still_uses_dropped_list(monkeypatch):
    feat_guid = "phon-feat-carrier-2"
    dropped: list = []
    ops = _phon_ops_for(feat_guid, sync_raise=None)
    _run_execute(
        monkeypatch, dropped=dropped, ctx_overrides={}, feat_guid=feat_guid,
        phon_ops=ops, carrier_side_effect=ValueError("no description write"),
    )
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "ImportResidue"
    assert rec.owner_kind == "FsClosedFeature"