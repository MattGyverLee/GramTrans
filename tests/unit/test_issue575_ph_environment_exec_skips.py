"""Issue #575: ph_environment_execute_action failures reach exec_skips."""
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


class _FakeEnv:
    def __init__(self, env_guid: str) -> None:
        self.guid = env_guid.lower()


def _run_execute(monkeypatch, *, dropped, ctx_overrides, env_guid: str,
                 env_ops, carrier_side_effect):
    monkeypatch.setattr(categories, "_guid_str_from",
                        lambda obj: getattr(obj, "guid", ""))
    new_env = SimpleNamespace()

    class _EnvironmentsOS:
        pass

    class _PhonData:
        EnvironmentsOS = _EnvironmentsOS()

    class _LangProject:
        PhonologicalDataOA = _PhonData()

    class _Cache:
        DefaultAnalWs = 1
        LangProject = _LangProject()

    monkeypatch.setattr(
        categories, "_create_with_guid",
        lambda *_a, **_k: (new_env, False),
    )
    monkeypatch.setattr(
        "gramtrans.Lib.residue.apply_carrier_b",
        MagicMock(side_effect=carrier_side_effect),
    )

    source = type("S", (), {"Environments": env_ops})()
    target = type("T", (), {"Cache": _Cache(), "Environments": env_ops})()
    ctx = SimpleNamespace(
        source_handle=source,
        target_handle=target,
        _dropped=dropped,
        **ctx_overrides,
    )
    action = PlannedAction(
        category=GrammarCategory.PH_ENVIRONMENT,
        source_guid=env_guid,
        intended_target_guid=env_guid,
        summary="t",
    )
    lcm_mock = MagicMock()
    with patch.dict("sys.modules", {"SIL": lcm_mock, "SIL.LCModel": lcm_mock}):
        categories.ph_environment_execute_action(
            action, ctx, WSMapping(entries=()), "tag",
        )


def _env_ops_for(guid: str, *, sync_raise: Exception | None):
    src_env = _FakeEnv(guid)

    class _Environments:
        def GetAll(self):
            return [src_env]

        def GetSyncableProperties(self, _obj):
            if sync_raise is not None:
                raise sync_raise
            return {}

        def ApplySyncableProperties(self, *_a, **_k):
            return None

    return _Environments()


def test_environment_sync_failure_reaches_exec_skips_when_dropped_none(monkeypatch):
    env_guid = "env-sync-1"
    ctx_overrides = {"_exec_skips": []}
    ops = _env_ops_for(env_guid, sync_raise=AttributeError("Environments sync missing"))
    _run_execute(
        monkeypatch, dropped=None, ctx_overrides=ctx_overrides, env_guid=env_guid,
        env_ops=ops, carrier_side_effect=None,
    )
    exec_skips = ctx_overrides["_exec_skips"]
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.PH_ENVIRONMENT
    assert skip.source_guid == env_guid
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "SyncableProperties" in skip.detail
    assert "Environments sync missing" in skip.detail


def test_environment_sync_failure_still_uses_dropped_list(monkeypatch):
    env_guid = "env-sync-2"
    dropped: list = []
    ops = _env_ops_for(env_guid, sync_raise=RuntimeError("apply failed"))
    _run_execute(
        monkeypatch, dropped=dropped, ctx_overrides={}, env_guid=env_guid,
        env_ops=ops, carrier_side_effect=None,
    )
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "SyncableProperties"
    assert rec.owner_kind == "PhEnvironment"
    assert "Environments sync failed" in rec.reason


def test_carrier_b_failure_reaches_exec_skips_when_dropped_none(monkeypatch):
    env_guid = "env-carrier-1"
    ctx_overrides = {"_exec_skips": []}
    ops = _env_ops_for(env_guid, sync_raise=None)
    _run_execute(
        monkeypatch, dropped=None, ctx_overrides=ctx_overrides, env_guid=env_guid,
        env_ops=ops, carrier_side_effect=RuntimeError("stamp failed"),
    )
    exec_skips = ctx_overrides["_exec_skips"]
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.PH_ENVIRONMENT
    assert skip.source_guid == env_guid
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "ImportResidue" in skip.detail
    assert "Carrier B" in skip.detail


def test_carrier_b_failure_still_uses_dropped_list(monkeypatch):
    env_guid = "env-carrier-2"
    dropped: list = []
    ops = _env_ops_for(env_guid, sync_raise=None)
    _run_execute(
        monkeypatch, dropped=dropped, ctx_overrides={}, env_guid=env_guid,
        env_ops=ops, carrier_side_effect=ValueError("no description write"),
    )
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "ImportResidue"
    assert rec.owner_kind == "PhEnvironment"