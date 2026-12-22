"""Issue #579: strata_execute_action failures reach exec_skips."""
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


class _FakeStratum:
    def __init__(self, stratum_guid: str) -> None:
        self.guid = stratum_guid.lower()


def _run_execute(monkeypatch, *, dropped, ctx_overrides, stratum_guid: str,
                 strata_ops, carrier_side_effect):
    monkeypatch.setattr(categories, "_guid_str_from",
                        lambda obj: getattr(obj, "guid", ""))
    new_stratum = SimpleNamespace()

    class _StrataOS:
        pass

    class _MorphData:
        StrataOS = _StrataOS()

    class _LangProject:
        MorphologicalDataOA = _MorphData()

    class _Cache:
        DefaultAnalWs = 1
        LangProject = _LangProject()

    monkeypatch.setattr(
        categories, "_create_with_guid",
        lambda *_a, **_k: (new_stratum, False),
    )
    monkeypatch.setattr(
        categories, "_run_tail_once",
        lambda *_a, **_k: None,
    )
    monkeypatch.setattr(
        "gramtrans.Lib.residue.apply_carrier_b",
        MagicMock(side_effect=carrier_side_effect),
    )

    source = type("S", (), {"Strata": strata_ops})()
    target = type("T", (), {"Cache": _Cache(), "Strata": strata_ops})()
    ctx = SimpleNamespace(
        source_handle=source,
        target_handle=target,
        _dropped=dropped,
        **ctx_overrides,
    )
    action = PlannedAction(
        category=GrammarCategory.STRATA,
        source_guid=stratum_guid,
        intended_target_guid=stratum_guid,
        summary="t",
    )
    lcm_mock = MagicMock()
    with patch.dict("sys.modules", {"SIL": lcm_mock, "SIL.LCModel": lcm_mock}):
        categories.strata_execute_action(
            action, ctx, WSMapping(entries=()), "tag",
        )


def _strata_ops_for(guid: str, *, sync_raise: Exception | None):
    src_stratum = _FakeStratum(guid)

    class _Strata:
        def GetAll(self):
            return [src_stratum]

        def GetSyncableProperties(self, _obj):
            if sync_raise is not None:
                raise sync_raise
            return {}

        def ApplySyncableProperties(self, *_a, **_k):
            return None

    return _Strata()


def test_stratum_sync_failure_reaches_exec_skips_when_dropped_none(monkeypatch):
    stratum_guid = "stratum-sync-1"
    ctx_overrides = {"_exec_skips": []}
    ops = _strata_ops_for(stratum_guid, sync_raise=AttributeError("Strata sync missing"))
    _run_execute(
        monkeypatch, dropped=None, ctx_overrides=ctx_overrides,
        stratum_guid=stratum_guid, strata_ops=ops, carrier_side_effect=None,
    )
    exec_skips = ctx_overrides["_exec_skips"]
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.STRATA
    assert skip.source_guid == stratum_guid
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "SyncableProperties" in skip.detail
    assert "Strata sync missing" in skip.detail


def test_stratum_sync_failure_still_uses_dropped_list(monkeypatch):
    stratum_guid = "stratum-sync-2"
    dropped: list = []
    ops = _strata_ops_for(stratum_guid, sync_raise=RuntimeError("apply failed"))
    _run_execute(
        monkeypatch, dropped=dropped, ctx_overrides={}, stratum_guid=stratum_guid,
        strata_ops=ops, carrier_side_effect=None,
    )
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "SyncableProperties"
    assert rec.owner_kind == "MoStratum"
    assert "Strata sync failed" in rec.reason


def test_carrier_b_failure_reaches_exec_skips_when_dropped_none(monkeypatch):
    stratum_guid = "stratum-carrier-1"
    ctx_overrides = {"_exec_skips": []}
    ops = _strata_ops_for(stratum_guid, sync_raise=None)
    _run_execute(
        monkeypatch, dropped=None, ctx_overrides=ctx_overrides,
        stratum_guid=stratum_guid, strata_ops=ops,
        carrier_side_effect=RuntimeError("stamp failed"),
    )
    exec_skips = ctx_overrides["_exec_skips"]
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.STRATA
    assert skip.source_guid == stratum_guid
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "ImportResidue" in skip.detail
    assert "Carrier B" in skip.detail


def test_carrier_b_failure_still_uses_dropped_list(monkeypatch):
    stratum_guid = "stratum-carrier-2"
    dropped: list = []
    ops = _strata_ops_for(stratum_guid, sync_raise=None)
    _run_execute(
        monkeypatch, dropped=dropped, ctx_overrides={}, stratum_guid=stratum_guid,
        strata_ops=ops, carrier_side_effect=ValueError("no description write"),
    )
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "ImportResidue"
    assert rec.owner_kind == "MoStratum"