"""Issue #837: create-time RestOf*RS helper must read-back after Add."""

from __future__ import annotations

from gramtrans.Lib import categories
from gramtrans.Lib.models import DroppedItemRecord, GrammarCategory, SkipReason


class _FakeMember:
    def __init__(self, guid: str) -> None:
        self.Guid = guid
        self.guid = guid


class _FakeColl:
    def __init__(self, items=None, *, silent_noop: bool = False):
        self.items = list(items or [])
        self._silent_noop = silent_noop

    def __iter__(self):
        return iter(self.items)

    def Add(self, item):
        if self._silent_noop:
            return None
        self.items.append(item)


class _FailAddColl(_FakeColl):
    def Add(self, item):  # noqa: ARG002
        raise TypeError("no method matches")


def test_silent_add_noop_reports_write_failed_drop():
    coll = _FakeColl(silent_noop=True)
    rule = type("Rule", (), {"RestOfAllosRS": coll})()
    member = _FakeMember("allo-1")
    dropped: list = []
    ok = categories._try_add_adhoc_rest_rs_member(
        rule, "RestOfAllosRS", member, "rule-1", dropped,
        owner_kind="MoAlloAdhocProhib",
    )
    assert ok is False
    assert coll.items == []
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "RestOfAllosRS"
    assert "WRITE_FAILED" in rec.reason
    assert "read-back" in rec.reason


def test_silent_add_noop_sinks_to_exec_skips():
    coll = _FakeColl(silent_noop=True)
    rule = type("Rule", (), {"RestOfMorphsRS": coll})()
    member = _FakeMember("msa-2")
    exec_skips = []
    ctx = type("Ctx", (), {"_exec_skips": exec_skips})()
    ok = categories._try_add_adhoc_rest_rs_member(
        rule, "RestOfMorphsRS", member, "rule-2", None,
        owner_kind="MoMorphAdhocProhib", ctx=ctx,
    )
    assert ok is False
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.ADHOC_COMPOUND_RULES
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "RestOfMorphsRS" in sk.detail
    assert "WRITE_FAILED" in sk.detail


def test_raising_add_still_reports_write_failed_drop():
    coll = _FailAddColl()
    rule = type("Rule", (), {"RestOfAllosRS": coll})()
    member = _FakeMember("allo-3")
    dropped: list = []
    ok = categories._try_add_adhoc_rest_rs_member(
        rule, "RestOfAllosRS", member, "rule-3", dropped,
        owner_kind="MoAlloAdhocProhib",
    )
    assert ok is False
    assert len(dropped) == 1
    assert "WRITE_FAILED" in dropped[0].reason
    assert "TypeError" in dropped[0].reason


def test_successful_add_still_returns_true():
    coll = _FakeColl()
    rule = type("Rule", (), {"RestOfAllosRS": coll})()
    member = _FakeMember("allo-4")
    dropped: list = []
    ok = categories._try_add_adhoc_rest_rs_member(
        rule, "RestOfAllosRS", member, "rule-4", dropped,
        owner_kind="MoAlloAdhocProhib",
    )
    assert ok is True
    assert dropped == []
    assert len(coll.items) == 1