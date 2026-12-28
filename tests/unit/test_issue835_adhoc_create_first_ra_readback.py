"""Issue #835: create-time First*RA helper must read-back after setattr."""

from __future__ import annotations

from gramtrans.Lib import categories
from gramtrans.Lib.models import DroppedItemRecord, GrammarCategory, SkipReason


class _FakeMember:
    def __init__(self, guid: str) -> None:
        self.Guid = guid
        self.guid = guid


class _NoOpFirstRa:
    def __init__(self) -> None:
        self._first = None

    @property
    def FirstAllomorphRA(self):
        return self._first

    @FirstAllomorphRA.setter
    def FirstAllomorphRA(self, value):  # noqa: ARG002 -- silent LCM no-op
        return None


class _RejectFirstRa:
    def __init__(self) -> None:
        self._first = None

    @property
    def FirstAllomorphRA(self):
        return self._first

    @FirstAllomorphRA.setter
    def FirstAllomorphRA(self, value):
        raise TypeError("RA binding failed")


def test_silent_first_ra_setattr_reports_write_failed_drop():
    rule = _NoOpFirstRa()
    member = _FakeMember("allo-1")
    dropped: list = []
    ok = categories._try_wire_adhoc_first_ra(
        rule, "FirstAllomorphRA", member, "rule-1", dropped,
        owner_kind="MoAlloAdhocProhib",
    )
    assert ok is False
    assert rule.FirstAllomorphRA is None
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "FirstAllomorphRA"
    assert "WRITE_FAILED" in rec.reason
    assert "read-back" in rec.reason


def test_silent_first_ra_setattr_sinks_to_exec_skips():
    rule = _NoOpFirstRa()
    member = _FakeMember("allo-2")
    exec_skips = []
    ctx = type("Ctx", (), {"_exec_skips": exec_skips})()
    ok = categories._try_wire_adhoc_first_ra(
        rule, "FirstAllomorphRA", member, "rule-2", None,
        owner_kind="MoAlloAdhocProhib", ctx=ctx,
    )
    assert ok is False
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.ADHOC_COMPOUND_RULES
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "FirstAllomorphRA" in sk.detail
    assert "WRITE_FAILED" in sk.detail


def test_raising_first_ra_still_reports_drop():
    rule = _RejectFirstRa()
    member = _FakeMember("allo-3")
    dropped: list = []
    ok = categories._try_wire_adhoc_first_ra(
        rule, "FirstAllomorphRA", member, "rule-3", dropped,
        owner_kind="MoAlloAdhocProhib",
    )
    assert ok is False
    assert len(dropped) == 1
    assert "WRITE_FAILED" in dropped[0].reason
    assert "TypeError" in dropped[0].reason