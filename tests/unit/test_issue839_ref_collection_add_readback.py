"""Issue #839: reference-collection Add helper must read-back after Add."""

from __future__ import annotations

from gramtrans.Lib import categories
from gramtrans.Lib.models import DroppedItemRecord, GrammarCategory, SkipReason


class _FakePossibility:
    def __init__(self, guid: str, name: str = "item"):
        self.Guid = guid
        self.guid = guid
        self.Name = name


class _SilentNoopColl:
    def __init__(self):
        self.items = []

    def __iter__(self):
        return iter(self.items)

    def Add(self, item):  # noqa: ARG002
        return None


class _RaiseAddColl(_SilentNoopColl):
    def Add(self, item):  # noqa: ARG002
        raise TypeError("Add binding failed")


def test_silent_add_noop_reports_write_failed_drop():
    item = _FakePossibility("eeeeeeee-0000-0000-0000-eeeeeeeeeeee")
    coll = _SilentNoopColl()
    dropped: list = []
    categories._add_resolved_to_reference_collection(
        coll, item, dropped=dropped,
        owner_class="LexSense", owner_guid="sense-1",
        src_obj=object(), field_name="DoNotPublishInRC",
        source_item=item,
    )
    assert coll.items == []
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "DoNotPublishInRC"
    assert "WRITE_FAILED" in rec.reason
    assert "read-back" in rec.reason


def test_silent_add_noop_sinks_to_exec_skips():
    item = _FakePossibility("aaaaaaaa-0000-0000-0000-aaaaaaaaaaaa")
    coll = _SilentNoopColl()
    exec_skips = []
    ctx = type("Ctx", (), {"_exec_skips": exec_skips})()
    categories._add_resolved_to_reference_collection(
        coll, item, dropped=None,
        owner_class="LexExampleSentence", owner_guid="ex-1",
        src_obj=object(), field_name="GenresRC",
        source_item=item, context=ctx,
    )
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.STEMS
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "GenresRC" in sk.detail
    assert "WRITE_FAILED" in sk.detail


def test_raising_add_still_reports_write_failed_drop():
    item = _FakePossibility("bbbbbbbb-0000-0000-0000-bbbbbbbbbbbb")
    coll = _RaiseAddColl()
    dropped: list = []
    categories._add_resolved_to_reference_collection(
        coll, item, dropped=dropped,
        owner_class="LexSense", owner_guid="sense-2",
        src_obj=object(), field_name="DoNotPublishInRC",
        source_item=item,
    )
    assert len(dropped) == 1
    assert "WRITE_FAILED" in dropped[0].reason
    assert "TypeError" in dropped[0].reason


def test_successful_add_leaves_collection_unchanged_on_drop_list():
    item = _FakePossibility("cccccccc-0000-0000-0000-cccccccccccc")

    class _OkColl(_SilentNoopColl):
        def Add(self, item):
            self.items.append(item)

    coll = _OkColl()
    dropped: list = []
    categories._add_resolved_to_reference_collection(
        coll, item, dropped=dropped,
        owner_class="LexSense", owner_guid="sense-3",
        src_obj=object(), field_name="DoNotPublishInRC",
        source_item=item,
    )
    assert dropped == []
    assert len(coll.items) == 1