"""Issue #422: LexReference TargetsRS failures must reach exec_skips without dropped."""
from __future__ import annotations

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    SkipReason,
)


class _FakeGuid:
    def __init__(self, guid):
        self.Guid = guid


class _RaisingTargetsRS:
    def Add(self, member):
        raise TypeError("binding gap")

    def Clear(self):
        pass

    def __iter__(self):
        return iter([])


class _FakeRel:
    def __init__(self):
        self.TargetsRS = _RaisingTargetsRS()


def test_try_add_lex_rel_targets_rs_member_uses_exec_skips_when_dropped_unwired():
    rel = _FakeRel()
    member = _FakeGuid("mem-1")
    exec_skips: list = []
    ctx = type("Ctx", (), {"_exec_skips": exec_skips})()
    ok = categories._try_add_lex_rel_targets_rs_member(
        rel, member, "rel-1", None, ctx)
    assert ok is False
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.STEMS
    assert sk.source_guid == "rel-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "TargetsRS" in sk.detail
    assert "WRITE_FAILED" in sk.detail  # R6/#843 reason shape


def test_try_add_lex_rel_targets_rs_member_still_records_dropped_when_wired():
    rel = _FakeRel()
    member = _FakeGuid("mem-1")
    dropped: list = []
    ok = categories._try_add_lex_rel_targets_rs_member(
        rel, member, "rel-2", dropped, None)
    assert ok is False
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "TargetsRS"
    assert rec.owner_guid == "rel-2"


def test_rebuild_targets_rs_records_exec_skips_per_member():
    rel = _FakeRel()
    members = [_FakeGuid("a"), _FakeGuid("b")]
    exec_skips: list = []
    ctx = type("Ctx", (), {"_exec_skips": exec_skips})()
    categories._rebuild_targets_rs_in_source_order(
        rel, members, dropped=None, rel_guid="rel-3", ctx=ctx)
    assert len(exec_skips) == 2
    assert all(sk.source_guid == "rel-3" for sk in exec_skips)