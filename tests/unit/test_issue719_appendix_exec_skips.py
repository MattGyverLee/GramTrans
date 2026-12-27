"""Issue #719: absent AppendixesRC drops reach exec_skips without _dropped."""
from __future__ import annotations

from gramtrans.Lib import categories
from gramtrans.Lib.models import GrammarCategory, SkipReason

WS_EN = 100


class _FakeMultiString:
    def __init__(self, data: dict | None = None) -> None:
        self._data = dict(data or {})


class _FakeAppendix:
    def __init__(self, guid: str) -> None:
        self.Guid = guid
        self.guid = guid


class _FakeTarget:
    def __init__(self, appendixes=()) -> None:
        self.appendixes = list(appendixes)


class _FakeSourceSense:
    def __init__(self, guid: str, appendixes=()) -> None:
        self.Guid = guid
        self.guid = guid
        self.ClassName = "LexSense"
        self.Gloss = _FakeMultiString({WS_EN: "gloss"})
        self.AppendixesRC = list(appendixes)


class _Ctx:
    def __init__(self) -> None:
        self._exec_skips = []
        self._closure_category = GrammarCategory.STEMS


def test_appendix_absent_reaches_exec_skips_with_throwaway_dropped():
    target = _FakeTarget(appendixes=[])
    absent = _FakeAppendix("ap-missing")
    sense = _FakeSourceSense("sense-g", appendixes=[absent])
    ctx = _Ctx()
    throwaway: list = []
    categories._resolve_sense_appendixes(
        sense, None, target, throwaway, context=ctx)
    assert throwaway == []
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category == GrammarCategory.STEMS
    assert skip.source_guid == "sense-g"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "AppendixesRC" in skip.detail
    assert "ap-missing" in skip.detail or "no LexAppendix" in skip.detail


def test_appendix_absent_still_records_explicit_dropped_list_without_context():
    target = _FakeTarget(appendixes=[])
    sense = _FakeSourceSense(
        "s-g", appendixes=[_FakeAppendix("ap-absent")])
    dropped: list = []
    categories._resolve_sense_appendixes(sense, None, target, dropped)
    assert len(dropped) == 1
    assert dropped[0].field_name == "AppendixesRC"