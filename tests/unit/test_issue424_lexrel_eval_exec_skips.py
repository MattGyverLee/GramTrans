"""Issue #424: LexRef evaluation drops reach exec_skips when dropped unwired."""
from __future__ import annotations

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    GrammarCategory,
    RunContext,
    SkipReason,
)


class _FakeGuid:
    def __init__(self, guid: str):
        self.Guid = guid


class _FakeList:
    def __init__(self, items=()):
        self._items = list(items)

    def __iter__(self):
        return iter(self._items)

    def Add(self, item):
        self._items.append(item)


class _FakeLexRefType:
    def __init__(self, guid: str, mapping_type: int):
        self.Guid = guid
        self.MappingType = mapping_type
        self.MembersOC = _FakeList()


class _FakeRelation:
    def __init__(self, rel_guid: str, owner, targets):
        self.Guid = rel_guid
        self.Owner = owner
        self.TargetsRS = list(targets)


class _FakeTgtType(_FakeLexRefType):
    def __init__(self, guid: str, mapping_type: int):
        super().__init__(guid, mapping_type)
        self.Name = _FakeList([_FakeGuid("name")])


class _FakeRefOA:
    def __init__(self, types):
        self.PossibilitiesOS = types


class _FakeLexDb:
    def __init__(self, ref_oa):
        self.ReferencesOA = ref_oa


class _FakeLangProject:
    def __init__(self, lex_db):
        self.LexDbOA = lex_db


class _FakeCache:
    def __init__(self, lang_proj):
        self.LangProject = lang_proj


class _FakeTarget:
    def __init__(self, ref_oa):
        self.Cache = _FakeCache(_FakeLangProject(_FakeLexDb(ref_oa)))


def _ctx_with_exec_skips(source, target) -> RunContext:
    ctx = RunContext(
        source_handle=source,
        source_project_name="Src",
        source_project_path="/src",
        target_handle=target,
        target_project_name="Tgt",
        target_project_path="/tgt",
        run_id="GT-test",
        started_at="2026-01-01T00:00:00",
    )
    exec_skips: list = []
    object.__setattr__(ctx, "_exec_skips", exec_skips)
    object.__setattr__(ctx, "_copy_set", {})
    return ctx


def test_append_type_not_found_reports_on_exec_skips_when_dropped_unwired():
    ctx = _ctx_with_exec_skips(_FakeTarget(_FakeList()), _FakeTarget(_FakeList()))
    src_type = _FakeLexRefType("type-1", mapping_type=10)
    categories._append_type_not_found(
        None, src_type, "type-1", "rel-1", ctx)
    skips = ctx._exec_skips
    assert len(skips) == 1
    skip = skips[0]
    assert skip.category == GrammarCategory.STEMS
    assert skip.source_guid == "type-1"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "MembersOC" in skip.detail
    assert "could not be created" in skip.detail


def test_pair_relation_below_minimum_reports_on_exec_skips():
    type_guid, rel_guid = "pair-type", "pair-rel"
    mapping_pair = 11  # kmtEntryOrSensePair
    src_type = _FakeLexRefType(type_guid, mapping_pair)
    m1 = _FakeGuid("only-member")
    src_rel = _FakeRelation(rel_guid, src_type, [m1])
    src_ref_oa = _FakeList([src_type])
    tgt_type = _FakeTgtType(type_guid, mapping_pair)
    source = _FakeTarget(src_ref_oa)
    target = _FakeTarget(_FakeList([tgt_type]))
    ctx = _ctx_with_exec_skips(source, target)
    # Member not in copy_set -> pair gate fires with < 2 copied members.
    result = categories._evaluate_lexical_relation(src_rel, ctx, None)
    assert result is None
    assert len(ctx._exec_skips) == 1
    assert ctx._exec_skips[0].source_guid == rel_guid
    assert "pair relation" in ctx._exec_skips[0].detail


def test_append_type_not_found_still_uses_dropped_collector_when_wired():
    dropped: list = []
    src_type = _FakeLexRefType("type-2", mapping_type=10)
    categories._append_type_not_found(
        dropped, src_type, "type-2", "rel-2", ctx=None)
    assert len(dropped) == 1
    assert dropped[0].owner_guid == "type-2"
    assert dropped[0].item_guid == "rel-2"