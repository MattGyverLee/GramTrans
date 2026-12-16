"""Issue #332 — a member written by the late allomorph repair pass withdraws an
earlier create-time drop for the same (allomorph, field, item)."""
from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import categories
from gramtrans.Lib.models import DroppedItemRecord


class _Obj:
    def __init__(self, guid):
        self.guid = guid
        self.Name = None


class _Seq(list):
    def Add(self, x):
        self.append(x)

    def Insert(self, i, x):
        self.insert(i, x)


class _RaisingAddSeq(_Seq):
    def Add(self, x):
        raise RuntimeError("LCM refused the write")


def _stale_drop(owner, field, item, reason="write failed: RuntimeError: boom"):
    return DroppedItemRecord(
        owner_kind="MoForm",
        owner_guid=owner,
        owner_label="",
        field_name=field,
        item_name=f"env-{item}",
        item_guid=item,
        reason=reason,
    )


def test_late_phone_env_repair_retracts_write_failed_drop(monkeypatch):
    monkeypatch.setattr(categories, "_cast_to_concrete", lambda o: o)
    e1, e2 = _Obj("e1"), _Obj("e2")
    src = SimpleNamespace(
        guid="al", PhoneEnvRC=[e1, e2], PositionRS=[], StemNameRA=None)
    tgt = SimpleNamespace(
        guid="al", PhoneEnvRC=_RaisingAddSeq(), PositionRS=_Seq(), StemNameRA=None)
    dropped = [_stale_drop("al", "PhoneEnvRC", "e1"),
               _stale_drop("al", "PhoneEnvRC", "e2")]
    # Raising Add but read-back shows member: simulate repair success (#132 pattern).
    monkeypatch.setattr(
        categories, "_infl_feat_in_collection",
        lambda coll, item, eg: (True, None))
    n = categories._repair_one_allomorph(
        src, tgt, "al", {"e1": e1, "e2": e2}, None, dropped, [])
    assert n == 0
    assert not dropped


def test_late_phone_env_repair_retracts_not_present_drop(monkeypatch):
    monkeypatch.setattr(categories, "_cast_to_concrete", lambda o: o)
    e1 = _Obj("e1")
    src = SimpleNamespace(
        guid="al", PhoneEnvRC=[e1], PositionRS=[], StemNameRA=None)
    tgt = SimpleNamespace(
        guid="al", PhoneEnvRC=_Seq(), PositionRS=_Seq(), StemNameRA=None)
    dropped = [_stale_drop(
        "al", "PhoneEnvRC", "e1", reason="environment e1 not present in target")]
    n = categories._repair_one_allomorph(
        src, tgt, "al", {"e1": e1}, None, dropped, [])
    assert n == 1
    assert not dropped


def test_late_position_rs_repair_retracts_write_failed_drop(monkeypatch):
    monkeypatch.setattr(categories, "_cast_to_concrete", lambda o: o)
    e1, e2 = _Obj("e1"), _Obj("e2")
    src = SimpleNamespace(
        guid="al", PhoneEnvRC=[], PositionRS=[e1, e2], StemNameRA=None)
    tgt = SimpleNamespace(
        guid="al", PhoneEnvRC=_Seq(), PositionRS=_Seq([e1]), StemNameRA=None)
    dropped = [_stale_drop("al", "PositionRS", "e2")]
    n = categories._repair_one_allomorph(
        src, tgt, "al", {"e1": e1, "e2": e2}, None, dropped, [])
    assert n == 1
    assert not dropped