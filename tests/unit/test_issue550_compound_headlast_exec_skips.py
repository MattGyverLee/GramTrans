"""Issue #550: MoEndoCompound HeadLast copy failures reach exec_skips when dropped is None."""
from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import categories
from gramtrans.Lib.models import DroppedItemRecord, GrammarCategory, SkipReason


class _RejectHeadLast:
    @property
    def HeadLast(self):
        raise AttributeError("HeadLast unreadable on source")


class _NoHeadLastTarget:
    def __setattr__(self, name, value):
        if name == "HeadLast":
            raise TypeError("target rejects HeadLast")
        object.__setattr__(self, name, value)


def _run_wire(*, dropped, ctx, rule_guid, src_rule, new_rule):
    target = SimpleNamespace(Cache=SimpleNamespace())
    categories._wire_compound_msas(
        src_rule, new_rule, "MoEndoCompound", target, target.Cache,
        object(), object(), lambda x: x,
        dropped=dropped, ctx=ctx, rule_guid=rule_guid,
    )


def test_headlast_copy_failure_reaches_exec_skips_when_dropped_none():
    src_rule = _RejectHeadLast()
    new_rule = SimpleNamespace()
    ctx = SimpleNamespace(_exec_skips=[])
    _run_wire(dropped=None, ctx=ctx, rule_guid="compound-headlast-1",
              src_rule=src_rule, new_rule=new_rule)
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category == GrammarCategory.ADHOC_COMPOUND_RULES
    assert skip.source_guid == "compound-headlast-1"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "HeadLast" in skip.detail


def test_headlast_copy_failure_still_uses_dropped_list():
    src_rule = SimpleNamespace(HeadLast=True)
    new_rule = _NoHeadLastTarget()
    dropped: list = []
    _run_wire(dropped=dropped, ctx=None, rule_guid="compound-headlast-2",
              src_rule=src_rule, new_rule=new_rule)
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "HeadLast"
    assert rec.owner_guid == "compound-headlast-2"
    assert rec.item_name == "True"