"""Issue #593: _sync_inflection_class_properties failures reach exec_skips."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    SkipReason,
    WSMapping,
)


class _FakeInflClass:
    def __init__(self, guid: str) -> None:
        self.guid = guid.lower()


def _ctx(*, dropped, exec_skips, infl_ops):
    target = type("T", (), {"Cache": SimpleNamespace(DefaultAnalWs=1),
                            "InflectionFeatures": infl_ops})()
    source = type("S", (), {"InflectionFeatures": infl_ops})()
    ns = SimpleNamespace(
        source_handle=source,
        target_handle=target,
    )
    if dropped is not None:
        ns._dropped = dropped
    if exec_skips is not None:
        ns._exec_skips = exec_skips
    return ns


def _infl_ops(*, sync_raise: Exception | None):
    class _Infl:
        def GetSyncableProperties(self, _src):
            if sync_raise is not None:
                raise sync_raise
            return {}

        def ApplySyncableProperties(self, *_a, **_k):
            return None

    return _Infl()


def test_closure_infl_class_sync_failure_reaches_exec_skips(monkeypatch):
    exec_skips: list = []
    class_guid = "ic-sync-593a"
    ctx = _ctx(
        dropped=None,
        exec_skips=exec_skips,
        infl_ops=_infl_ops(sync_raise=AttributeError("infl class sync missing")),
    )
    monkeypatch.setattr(
        categories, "_guid_str_from",
        lambda obj: getattr(obj, "guid", "") or "",
    )
    monkeypatch.setattr(
        "gramtrans.Lib.residue.apply_carrier_b",
        MagicMock(return_value=True),
    )
    categories._sync_inflection_class_properties(
        ctx, _FakeInflClass(class_guid), _FakeInflClass(class_guid),
        WSMapping(entries=()), "tag",
    )
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.INFLECTION_CLASSES
    assert skip.source_guid == class_guid
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "SyncableProperties" in skip.detail
    assert "infl class sync missing" in skip.detail


def test_closure_infl_class_sync_failure_still_uses_dropped_list(monkeypatch):
    dropped: list = []
    class_guid = "ic-sync-593b"
    ctx = _ctx(
        dropped=dropped,
        exec_skips=None,
        infl_ops=_infl_ops(sync_raise=RuntimeError("sync boom")),
    )
    monkeypatch.setattr(
        categories, "_guid_str_from",
        lambda obj: getattr(obj, "guid", "") or "",
    )
    monkeypatch.setattr(
        "gramtrans.Lib.residue.apply_carrier_b",
        MagicMock(return_value=True),
    )
    categories._sync_inflection_class_properties(
        ctx, _FakeInflClass(class_guid), _FakeInflClass(class_guid),
        WSMapping(entries=()), "tag",
    )
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.owner_kind == "MoInflClass"
    assert rec.field_name == "SyncableProperties"
    assert rec.item_guid == class_guid
    assert "sync boom" in rec.reason


def test_closure_infl_class_carrier_b_reaches_exec_skips(monkeypatch):
    exec_skips: list = []
    class_guid = "ic-carrier-593c"
    ctx = _ctx(
        dropped=None,
        exec_skips=exec_skips,
        infl_ops=_infl_ops(sync_raise=None),
    )
    monkeypatch.setattr(
        categories, "_guid_str_from",
        lambda obj: getattr(obj, "guid", "") or "",
    )
    monkeypatch.setattr(
        "gramtrans.Lib.residue.apply_carrier_b",
        MagicMock(side_effect=ValueError("carrier B failed")),
    )
    categories._sync_inflection_class_properties(
        ctx, _FakeInflClass(class_guid), _FakeInflClass(class_guid),
        WSMapping(entries=()), "tag",
    )
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.INFLECTION_CLASSES
    assert skip.source_guid == class_guid
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "ImportResidue" in skip.detail
    assert "carrier B failed" in skip.detail