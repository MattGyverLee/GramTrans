"""Issue #432: sense-list `.Add()` failures must reach exec_skips without _dropped."""
from __future__ import annotations

from gramtrans.Lib import categories
from gramtrans.Lib.models import DroppedItemRecord, GrammarCategory, SkipReason

WS_EN = 100


class _FakeMultiString:
    def __init__(self, data: dict | None = None) -> None:
        self._data = dict(data or {})


class _FakeColl:
    def __init__(self, fail: Exception | None = None):
        self._fail = fail

    def Add(self, item):
        if self._fail is not None:
            raise self._fail
        return None

    def __iter__(self):
        return iter(())


class _FakeAppendix:
    def __init__(self, guid):
        self.Guid = guid
        self.guid = guid


class _FakeTarget:
    def __init__(self, appendixes=()):
        self.appendixes = list(appendixes)


class _FakeSourceSense:
    def __init__(self, guid, appendixes=()):
        self.Guid = guid
        self.guid = guid
        self.ClassName = "LexSense"
        self.Gloss = _FakeMultiString({WS_EN: "gloss"})
        self.AppendixesRC = list(appendixes)


class _Ctx:
    def __init__(self):
        self._exec_skips = []
        self._closure_category = GrammarCategory.STEMS


def test_appendix_add_failure_reaches_exec_skips_without_dropped_collector():
    tgt_ap = _FakeAppendix("ap-g")
    target = _FakeTarget(appendixes=[tgt_ap])
    sense = _FakeSourceSense("sense-g", appendixes=[_FakeAppendix("ap-g")])
    new_sense = type("Sense", (), {
        "AppendixesRC": _FakeColl(fail=RuntimeError("boom")),
    })()
    ctx = _Ctx()
    throwaway: list = []
    categories._resolve_sense_appendixes(
        sense, new_sense, target, throwaway, context=ctx)
    assert throwaway == []
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category == GrammarCategory.STEMS
    assert skip.source_guid == "sense-g"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "AppendixesRC" in skip.detail
    assert "could not be added" in skip.detail


def test_explicit_dropped_list_still_works_without_context():
    tgt_ap = _FakeAppendix("ap-g")
    target = _FakeTarget(appendixes=[tgt_ap])
    sense = _FakeSourceSense("s-g", appendixes=[_FakeAppendix("ap-g")])
    new_sense = object()
    dropped: list = []
    categories._resolve_sense_appendixes(sense, new_sense, target, dropped)
    assert len(dropped) == 1
    assert isinstance(dropped[0], DroppedItemRecord)
    assert dropped[0].field_name == "AppendixesRC"