"""Issue #378: MembersOC-unreadable LexRefType losses must not use a throwaway list."""

from gramtrans.Lib import categories
from gramtrans.Lib.models import GrammarCategory, SkipReason
from tests.unit.test_038_t123_lexrel_base_typed_proxy import (
    _BaseTypedPossibility,
    _Member,
    _RefList,
    _Rel,
    _Source,
)


def test_members_unreadable_without_dropped_uses_exec_skips():
    rel = _Rel("rel-1", targets=[_Member("sense-1")])
    proxy = _BaseTypedPossibility("type-1", hidden_members=[rel])
    source = _Source(_RefList([proxy]))
    exec_skips: list = []
    ctx = type("Ctx", (), {"_exec_skips": exec_skips})()

    found = list(categories._iter_relations_touching_copy_set(
        source, {"sense-1": True}, dropped=None, context=ctx))

    assert found == []
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.STEMS
    assert sk.source_guid == "type-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "MembersOC unreadable" in sk.detail


def test_members_unreadable_still_records_drop_when_collector_present():
    rel = _Rel("rel-1", targets=[_Member("sense-1")])
    proxy = _BaseTypedPossibility("type-1", hidden_members=[rel])
    source = _Source(_RefList([proxy]))
    dropped: list = []

    found = list(categories._iter_relations_touching_copy_set(
        source, {"sense-1": True}, dropped=dropped, context=None))

    assert found == []
    assert len(dropped) == 1
    assert dropped[0].field_name == "MembersOC"