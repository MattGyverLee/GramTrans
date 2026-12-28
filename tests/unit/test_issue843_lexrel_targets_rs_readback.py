"""Issue #843: LexReference TargetsRS Add helper must read-back after Add."""

from __future__ import annotations

from gramtrans.Lib import categories
from gramtrans.Lib.models import DroppedItemRecord, GrammarCategory, SkipReason


class _FakeMember:
    def __init__(self, guid: str, name: str = "entry") -> None:
        self.Guid = guid
        self.guid = guid
        self.Name = name


class _FakeRel:
    def __init__(self, targets_rs) -> None:
        self.TargetsRS = targets_rs


class _SilentNoopTargetsRS:
    def __init__(self) -> None:
        self._items: list = []

    def __iter__(self):
        return iter(self._items)

    def Add(self, member):  # noqa: ARG002
        return None


class _RaiseAddTargetsRS(_SilentNoopTargetsRS):
    def Add(self, member):  # noqa: ARG002
        raise TypeError("TargetsRS.Add binding failed")


class _OkTargetsRS(_SilentNoopTargetsRS):
    def Add(self, member):
        self._items.append(member)


def test_silent_add_noop_reports_write_failed_drop():
    member = _FakeMember("eeeeeeee-0000-0000-0000-eeeeeeeeeeee")
    rel = _FakeRel(_SilentNoopTargetsRS())
    dropped: list = []
    ok = categories._try_add_lex_rel_targets_rs_member(
        rel, member, "rel-1", dropped)
    assert ok is False
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "TargetsRS"
    assert "WRITE_FAILED" in rec.reason
    assert "read-back" in rec.reason


def test_silent_add_noop_sinks_to_exec_skips():
    member = _FakeMember("aaaaaaaa-0000-0000-0000-aaaaaaaaaaaa")
    rel = _FakeRel(_SilentNoopTargetsRS())
    exec_skips = []
    ctx = type("Ctx", (), {"_exec_skips": exec_skips})()
    ok = categories._try_add_lex_rel_targets_rs_member(
        rel, member, "rel-2", None, ctx)
    assert ok is False
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.STEMS
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "TargetsRS" in sk.detail
    assert "WRITE_FAILED" in sk.detail


def test_raising_add_still_reports_write_failed_drop():
    member = _FakeMember("bbbbbbbb-0000-0000-0000-bbbbbbbbbbbb")
    rel = _FakeRel(_RaiseAddTargetsRS())
    dropped: list = []
    ok = categories._try_add_lex_rel_targets_rs_member(
        rel, member, "rel-3", dropped)
    assert ok is False
    assert len(dropped) == 1
    assert "WRITE_FAILED" in dropped[0].reason
    assert "TypeError" in dropped[0].reason


def test_successful_add_returns_true_without_drop():
    member = _FakeMember("cccccccc-0000-0000-0000-cccccccccccc")
    rel = _FakeRel(_OkTargetsRS())
    dropped: list = []
    ok = categories._try_add_lex_rel_targets_rs_member(
        rel, member, "rel-4", dropped)
    assert ok is True
    assert dropped == []
    assert len(list(rel.TargetsRS)) == 1