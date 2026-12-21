"""Issue #382: ExceptionFeaturesOC failures must not vanish without a drop sink."""

from types import SimpleNamespace

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    SkipReason,
)


class _FakeVal:
    def __init__(self, guid: str) -> None:
        self.guid = guid
        self.Guid = guid


class _RaisingExcOC:
    def __init__(self) -> None:
        self._items = []

    def Add(self, _obj) -> None:
        raise TypeError("binding gap")

    def __iter__(self):
        return iter(self._items)


def test_write_failed_without_dropped_uses_exec_skips():
    val = _FakeVal("v-1")
    coll = _RaisingExcOC()
    exec_skips = []
    ok = categories._try_add_exception_features_oc_member(
        coll, val, pos_guid="p-1", val_guid="v-1",
        dropped=None, context=SimpleNamespace(_exec_skips=exec_skips))
    assert ok is False
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.GRAM_CATEGORIES
    assert sk.source_guid == "p-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "WRITE_FAILED" in sk.detail


def test_write_failed_still_records_drop_when_collector_present():
    val = _FakeVal("v-2")
    coll = _RaisingExcOC()
    dropped = []
    ok = categories._try_add_exception_features_oc_member(
        coll, val, pos_guid="p-2", val_guid="v-2", dropped=dropped)
    assert ok is False
    assert len(dropped) == 1
    assert isinstance(dropped[0], DroppedItemRecord)
    assert dropped[0].field_name == "ExceptionFeaturesOC"