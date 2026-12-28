"""Issue #386: affix-template slot Add failures must reach _exec_skips without _dropped."""
from __future__ import annotations

from gramtrans.Lib import categories
from gramtrans.Lib.models import GrammarCategory, Skip, SkipReason


class _FakeSlot:
    def __init__(self, guid: str) -> None:
        self.Guid = guid
        self.guid = guid


class _RaiseOnAdd(list):
    def Add(self, item):
        raise TypeError("No method matches given arguments")


class _Ctx:
    def __init__(self) -> None:
        self._exec_skips: list = []


def test_template_slot_add_failure_appends_exec_skip_when_no_drop_collector():
    coll = _RaiseOnAdd()
    slot = _FakeSlot("slot-guid")
    ctx = _Ctx()
    categories._try_add_affix_template_slot_member(
        coll, slot, template_guid="tpl-guid", seq_name="PrefixSlotsRS",
        src_slot=slot, dropped=None, context=ctx,
    )
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert isinstance(skip, Skip)
    assert skip.category == GrammarCategory.AFFIX_TEMPLATES
    assert skip.source_guid == "tpl-guid"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "PrefixSlotsRS" in skip.detail
    assert "WRITE_FAILED" in skip.detail
    assert "TypeError" in skip.detail


def test_template_slot_add_failure_still_prefers_dropped_collector():
    coll = _RaiseOnAdd()
    slot = _FakeSlot("slot-guid")
    ctx = _Ctx()
    dropped: list = []
    categories._try_add_affix_template_slot_member(
        coll, slot, template_guid="tpl-guid", seq_name="SuffixSlotsRS",
        src_slot=slot, dropped=dropped, context=ctx,
    )
    assert len(dropped) == 1
    assert ctx._exec_skips == []