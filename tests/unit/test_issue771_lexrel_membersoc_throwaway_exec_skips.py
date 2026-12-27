"""Issue #771: MembersOC-unreadable LexRefType losses reach exec_skips with throwaway dropped=[]."""
from __future__ import annotations

from gramtrans.Lib import categories
from gramtrans.Lib.models import GrammarCategory, SkipReason
from tests.unit.test_038_t123_lexrel_base_typed_proxy import (
    _BaseTypedPossibility,
    _Member,
    _RefList,
    _Rel,
    _Source,
)


def test_members_unreadable_throwaway_dropped_uses_exec_skips():
    rel = _Rel("rel-1", targets=[_Member("sense-1")])
    proxy = _BaseTypedPossibility("type-1", hidden_members=[rel])
    source = _Source(_RefList([proxy]))
    throwaway: list = []
    exec_skips: list = []
    ctx = type("Ctx", (), {"_exec_skips": exec_skips})()

    found = list(categories._iter_relations_touching_copy_set(
        source, {"sense-1": True}, dropped=throwaway, context=ctx))

    assert found == []
    assert throwaway == []
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.STEMS
    assert sk.source_guid == "type-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "MembersOC unreadable" in sk.detail


def test_members_unreadable_context_dropped_takes_precedence_over_throwaway():
    rel = _Rel("rel-1", targets=[_Member("sense-1")])
    proxy = _BaseTypedPossibility("type-1", hidden_members=[rel])
    source = _Source(_RefList([proxy]))
    throwaway: list = []
    wired: list = []
    exec_skips: list = []
    ctx = type("Ctx", (), {"_dropped": wired, "_exec_skips": exec_skips})()

    list(categories._iter_relations_touching_copy_set(
        source, {"sense-1": True}, dropped=throwaway, context=ctx))

    assert len(wired) == 1
    assert throwaway == []
    assert exec_skips == []