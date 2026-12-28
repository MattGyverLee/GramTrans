"""Issue #418: adhoc compound rule drops reach exec_skips when dropped is None."""
from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    SkipReason,
)


class _FailSetattrRule:
    def __setattr__(self, name, value):
        if name in ("FirstAllomorphRA", "FirstMorphemeRA"):
            raise RuntimeError("assign rejected")
        super().__setattr__(name, value)


class _FailAddSeq:
    def Add(self, _member):
        raise TypeError("Add rejected")


def test_unresolved_member_reaches_exec_skips_when_dropped_none():
    ctx = SimpleNamespace(_exec_skips=[])
    categories._report_adhoc_unresolved_member(
        None, owner_kind="MoAlloAdhocProhib", rule_guid="rule-1",
        field_name="FirstAllomorphRA", member_guid="allo-missing", ctx=ctx,
    )
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category == GrammarCategory.ADHOC_COMPOUND_RULES
    assert skip.source_guid == "rule-1"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "FirstAllomorphRA" in skip.detail
    assert "allo-missing" in skip.detail


def test_unresolved_member_still_uses_dropped_list():
    dropped = []
    categories._report_adhoc_unresolved_member(
        dropped, owner_kind="MoAlloAdhocProhib", rule_guid="rule-1",
        field_name="RestOfAllosRS", member_guid="allo-tail",
    )
    assert len(dropped) == 1
    assert isinstance(dropped[0], DroppedItemRecord)
    assert dropped[0].item_guid == "allo-tail"


def test_first_ra_assign_failure_reaches_exec_skips():
    ctx = SimpleNamespace(_exec_skips=[])
    rule = _FailSetattrRule()
    member = SimpleNamespace(Guid="mem-9")
    ok = categories._try_wire_adhoc_first_ra(
        rule, "FirstAllomorphRA", member, "rule-9", None,
        owner_kind="MoAlloAdhocProhib", ctx=ctx,
    )
    assert ok is False
    assert len(ctx._exec_skips) == 1
    # #835: assign failures now report WRITE_FAILED detail (parity with
    # test_issue132 / test_issue835) instead of "assignment failed".
    assert "WRITE_FAILED" in ctx._exec_skips[0].detail
    assert "assign rejected" in ctx._exec_skips[0].detail


def test_rest_rs_add_failure_reaches_exec_skips():
    ctx = SimpleNamespace(_exec_skips=[])
    rule = SimpleNamespace(RestOfAllosRS=_FailAddSeq())
    member = SimpleNamespace(Guid="mem-2")
    ok = categories._try_add_adhoc_rest_rs_member(
        rule, "RestOfAllosRS", member, "rule-2", None,
        owner_kind="MoAlloAdhocProhib", ctx=ctx,
    )
    assert ok is False
    assert len(ctx._exec_skips) == 1
    # #837: Add failures now report WRITE_FAILED detail (parity with #835).
    assert "WRITE_FAILED" in ctx._exec_skips[0].detail
    assert "Add rejected" in ctx._exec_skips[0].detail


def test_rest_rs_missing_collection_reaches_exec_skips():
    ctx = SimpleNamespace(_exec_skips=[])
    rule = SimpleNamespace(RestOfMorphsRS=None)
    member = SimpleNamespace(Guid="msa-1")
    ok = categories._try_add_adhoc_rest_rs_member(
        rule, "RestOfMorphsRS", member, "rule-3", None,
        owner_kind="MoMorphAdhocProhib", ctx=ctx,
    )
    assert ok is False
    assert len(ctx._exec_skips) == 1
    assert "collection missing" in ctx._exec_skips[0].detail