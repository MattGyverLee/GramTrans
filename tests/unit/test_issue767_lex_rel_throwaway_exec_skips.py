"""Issue #767: lex-rel drops reach exec_skips with throwaway dropped=[]."""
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


def test_targets_rs_add_uses_exec_skips_with_throwaway_dropped_list():
    rel = _FakeRel()
    member = _FakeGuid("mem-1")
    exec_skips: list = []
    ctx = type("Ctx", (), {"_exec_skips": exec_skips})()
    ok = categories._try_add_lex_rel_targets_rs_member(
        rel, member, "rel-1", [], ctx)
    assert ok is False
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.STEMS
    assert sk.source_guid == "rel-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED


def test_report_lex_rel_drop_throwaway_prefers_ctx_dropped():
    wired: list = []
    exec_skips: list = []
    ctx = type("Ctx", (), {"_dropped": wired, "_exec_skips": exec_skips})()
    rec = DroppedItemRecord(
        owner_kind="LexReference",
        owner_guid="rel-x",
        owner_label="",
        field_name="TargetsRS",
        item_name="m",
        item_guid="m",
        reason="test",
    )
    categories._report_lex_rel_drop([], rec, ctx)
    assert len(wired) == 1
    assert len(exec_skips) == 0