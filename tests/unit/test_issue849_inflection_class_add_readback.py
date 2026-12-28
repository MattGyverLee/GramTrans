"""Issue #849: closure inflection-class owner collection Add must read-back."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from gramtrans.Lib import categories as cat_mod
from gramtrans.Lib.models import DroppedItemRecord, GrammarCategory, SkipReason

SRC_ANAL, TGT_ANAL = 302, 402
SRC_VERN, TGT_VERN = 301, 401


class _Coll(list):
    def Add(self, item):  # noqa: N802 -- mirrors LCM
        self.append(item)


class _NoOpAddColl(list):
    def Add(self, item):  # noqa: N802 -- silent no-op
        pass


class _RaisingColl(list):
    def Add(self, item):  # noqa: N802
        raise TypeError("Add rejected")


class _Pos:
    def __init__(self, guid, owner=None):
        self.guid = guid
        self.Guid = guid
        self.ClassName = "PartOfSpeech"
        self.Owner = owner
        self.InflectionClassesOC = _Coll()


class _InflClass:
    def __init__(self, guid, owner=None):
        self.guid = guid
        self.Guid = guid
        self.ClassName = "MoInflClass"
        self.Owner = owner
        self.SubclassesOC = _Coll()


class _PosAccessor:
    def __init__(self, poses):
        self._poses = list(poses)

    def GetAll(self, recursive=False):
        return list(self._poses)


class _Handle:
    def __init__(self, poses, vern, anal):
        self.POS = _PosAccessor(poses)
        self.Cache = SimpleNamespace(DefaultAnalWs=anal)
        self._vern = vern
        self._anal = anal


class _Ctx:
    def __init__(self, source_handle, target_handle):
        self.source_handle = source_handle
        self.target_handle = target_handle
        self._exec_skips = []
        self._dropped = None


@pytest.fixture
def guids_are_lowercase_attrs(monkeypatch):
    monkeypatch.setattr(
        cat_mod, "_guid_str_from",
        lambda obj: str(getattr(obj, "guid", "") or "").lower())


@pytest.fixture
def infl_class_factory(monkeypatch):
    class _Factory:
        def Create(self, guid):
            return _InflClass(str(guid))

    monkeypatch.setattr(
        cat_mod, "_get_inflection_class_factory", lambda _t: _Factory())
    monkeypatch.setattr(cat_mod, "_guid_arg_for_create", lambda g: g)
    monkeypatch.setattr(
        cat_mod, "_find_target_inflection_class", lambda _t, _g: None)
    monkeypatch.setattr(
        cat_mod, "_sync_inflection_class_properties", lambda *a, **k: None)


def _same_guid_pos_pair():
    pos_guid = "pos-ic"
    src_pos = _Pos(pos_guid)
    dst_pos = _Pos(pos_guid)
    source = _Handle([src_pos], SRC_VERN, SRC_ANAL)
    target = _Handle([dst_pos], TGT_VERN, TGT_ANAL)
    src_class = _InflClass("ic-new", owner=src_pos)
    return src_class, dst_pos, _Ctx(source, target)


def test_silent_add_no_op_returns_none_and_exec_skips(
    guids_are_lowercase_attrs, infl_class_factory,
):
    src_class, dst_pos, ctx = _same_guid_pos_pair()
    dst_pos.InflectionClassesOC = _NoOpAddColl()
    got = cat_mod.resolve_or_create_inflection_class(ctx, src_class, {}, "tag")
    assert got is None
    assert list(dst_pos.InflectionClassesOC) == []
    assert len(ctx._exec_skips) == 1
    assert ctx._exec_skips[0].category is GrammarCategory.INFLECTION_CLASSES
    assert "WRITE_FAILED" in ctx._exec_skips[0].detail
    assert "read-back" in ctx._exec_skips[0].detail


def test_add_exception_returns_none_and_reports(
    guids_are_lowercase_attrs, infl_class_factory,
):
    src_class, dst_pos, ctx = _same_guid_pos_pair()
    dst_pos.InflectionClassesOC = _RaisingColl()
    got = cat_mod.resolve_or_create_inflection_class(ctx, src_class, {}, "tag")
    assert got is None
    assert len(ctx._exec_skips) == 1
    assert "TypeError" in ctx._exec_skips[0].detail


def test_successful_add_still_returns_class(
    guids_are_lowercase_attrs, infl_class_factory,
):
    src_class, dst_pos, ctx = _same_guid_pos_pair()
    got = cat_mod.resolve_or_create_inflection_class(ctx, src_class, {}, "tag")
    assert got is not None
    assert [c.guid for c in dst_pos.InflectionClassesOC] == ["ic-new"]
    assert ctx._exec_skips == []


def test_failure_records_dropped_when_wired(
    guids_are_lowercase_attrs, infl_class_factory,
):
    src_class, dst_pos, ctx = _same_guid_pos_pair()
    ctx._dropped = []
    dst_pos.InflectionClassesOC = _NoOpAddColl()
    got = cat_mod.resolve_or_create_inflection_class(ctx, src_class, {}, "tag")
    assert got is None
    assert len(ctx._dropped) == 1
    rec = ctx._dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "InflectionClassesOC"
    assert "WRITE_FAILED" in rec.reason