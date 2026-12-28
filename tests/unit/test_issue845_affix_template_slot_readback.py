"""Issue #845: affix-template slot Add helper must read-back after Add."""

from __future__ import annotations

from gramtrans.Lib import categories
from gramtrans.Lib.models import DroppedItemRecord, GrammarCategory, SkipReason


class _FakeSlot:
    def __init__(self, guid: str) -> None:
        self.Guid = guid
        self.guid = guid


class _SilentNoopSeq:
    def __init__(self) -> None:
        self._items: list = []

    def __iter__(self):
        return iter(self._items)

    def Add(self, _item):  # noqa: ARG002
        return None


class _RaiseAddSeq(_SilentNoopSeq):
    def Add(self, _item):  # noqa: ARG002
        raise TypeError("binding failed")


class _OkSeq(_SilentNoopSeq):
    def Add(self, item):
        self._items.append(item)


def test_silent_add_noop_reports_write_failed_drop():
    coll = _SilentNoopSeq()
    slot = _FakeSlot("ssssssss-0000-0000-0000-ssssssssssss")
    dropped: list = []
    categories._try_add_affix_template_slot_member(
        coll, slot, template_guid="tpl-1", seq_name="PrefixSlotsRS",
        src_slot=slot, dropped=dropped,
    )
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "PrefixSlotsRS"
    assert "WRITE_FAILED" in rec.reason
    assert "read-back" in rec.reason


def test_silent_add_noop_sinks_to_exec_skips():
    coll = _SilentNoopSeq()
    slot = _FakeSlot("aaaaaaaa-0000-0000-0000-aaaaaaaaaaaa")
    exec_skips = []
    ctx = type("Ctx", (), {"_exec_skips": exec_skips})()
    categories._try_add_affix_template_slot_member(
        coll, slot, template_guid="tpl-2", seq_name="SuffixSlotsRS",
        src_slot=slot, dropped=None, context=ctx,
    )
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.AFFIX_TEMPLATES
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "WRITE_FAILED" in sk.detail
    assert "SuffixSlotsRS" in sk.detail


def test_raising_add_still_reports_write_failed_drop():
    coll = _RaiseAddSeq()
    slot = _FakeSlot("bbbbbbbb-0000-0000-0000-bbbbbbbbbbbb")
    dropped: list = []
    categories._try_add_affix_template_slot_member(
        coll, slot, template_guid="tpl-3", seq_name="InfixSlotsRS",
        src_slot=slot, dropped=dropped,
    )
    assert len(dropped) == 1
    assert "WRITE_FAILED" in dropped[0].reason
    assert "TypeError" in dropped[0].reason


def test_successful_add_no_drop():
    coll = _OkSeq()
    slot = _FakeSlot("cccccccc-0000-0000-0000-cccccccccccc")
    dropped: list = []
    categories._try_add_affix_template_slot_member(
        coll, slot, template_guid="tpl-4", seq_name="PrefixSlotsRS",
        src_slot=slot, dropped=dropped,
    )
    assert dropped == []
    assert len(coll._items) == 1