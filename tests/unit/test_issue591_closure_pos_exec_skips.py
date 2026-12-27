"""Issue #591: _sync_pos_properties failures reach exec_skips."""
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


class _FakePos:
    def __init__(self, guid: str) -> None:
        self.guid = guid.lower()


def _ctx(*, dropped, exec_skips, pos_ops):
    target = type("T", (), {"Cache": SimpleNamespace(DefaultAnalWs=1),
                            "POS": pos_ops})()
    source = type("S", (), {"POS": pos_ops})()
    ns = SimpleNamespace(
        source_handle=source,
        target_handle=target,
    )
    if dropped is not None:
        ns._dropped = dropped
    if exec_skips is not None:
        ns._exec_skips = exec_skips
    return ns


def _pos_ops(*, sync_raise: Exception | None):
    class _POS:
        def GetSyncableProperties(self, _src):
            if sync_raise is not None:
                raise sync_raise
            return {}

        def ApplySyncableProperties(self, *_a, **_k):
            return None

    return _POS()


def test_closure_pos_sync_failure_reaches_exec_skips(monkeypatch):
    exec_skips: list = []
    pos_guid = "pos-sync-591a"
    ctx = _ctx(dropped=None, exec_skips=exec_skips,
               pos_ops=_pos_ops(sync_raise=AttributeError("POS sync missing")))
    monkeypatch.setattr(
        categories, "_guid_str_from",
        lambda obj: getattr(obj, "guid", "") or "",
    )
    monkeypatch.setattr(
        "gramtrans.Lib.residue.apply_carrier_b",
        MagicMock(return_value=True),
    )
    categories._sync_pos_properties(
        ctx, _FakePos(pos_guid), _FakePos(pos_guid),
        WSMapping(entries=()), "tag",
    )
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.GRAM_CATEGORIES
    assert skip.source_guid == pos_guid
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "SyncableProperties" in skip.detail
    assert "POS sync missing" in skip.detail


def test_closure_pos_sync_failure_still_uses_dropped_list(monkeypatch):
    dropped: list = []
    pos_guid = "pos-sync-591b"
    ctx = _ctx(dropped=dropped, exec_skips=None,
               pos_ops=_pos_ops(sync_raise=RuntimeError("apply failed")))
    monkeypatch.setattr(
        categories, "_guid_str_from",
        lambda obj: getattr(obj, "guid", "") or "",
    )
    monkeypatch.setattr(
        "gramtrans.Lib.residue.apply_carrier_b",
        MagicMock(return_value=True),
    )
    categories._sync_pos_properties(
        ctx, _FakePos(pos_guid), _FakePos(pos_guid),
        WSMapping(entries=()), "tag",
    )
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "SyncableProperties"
    assert rec.owner_kind == "PartOfSpeech"
    assert "POS sync failed" in rec.reason


def test_closure_pos_carrier_b_reaches_exec_skips(monkeypatch):
    exec_skips: list = []
    pos_guid = "pos-carrier-591c"
    ctx = _ctx(dropped=None, exec_skips=exec_skips,
               pos_ops=_pos_ops(sync_raise=None))
    monkeypatch.setattr(
        categories, "_guid_str_from",
        lambda obj: getattr(obj, "guid", "") or "",
    )
    monkeypatch.setattr(
        "gramtrans.Lib.residue.apply_carrier_b",
        MagicMock(side_effect=RuntimeError("stamp failed")),
    )
    categories._sync_pos_properties(
        ctx, _FakePos(pos_guid), _FakePos(pos_guid),
        WSMapping(entries=()), "tag",
    )
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.GRAM_CATEGORIES
    assert skip.source_guid == pos_guid
    assert "ImportResidue" in skip.detail
    assert "Carrier B" in skip.detail