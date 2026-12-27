"""Issue #721: unmirrored ThesaurusItemsRC drops reach exec_skips without _dropped."""
from __future__ import annotations

from gramtrans.Lib import categories
from gramtrans.Lib.models import GrammarCategory, SkipReason

WS_EN = 100


class _FakeMultiString:
    def __init__(self, data: dict | None = None) -> None:
        self._data = dict(data or {})


class _FakeGuidObj:
    def __init__(self, guid: str, name: str = "") -> None:
        self.Guid = guid
        self.guid = guid
        self.Name = _FakeMultiString({WS_EN: name} if name else {})


class _FakePossItem(_FakeGuidObj):
    def __init__(self, guid: str, name: str = "", owner=None) -> None:
        super().__init__(guid, name)
        self.Owner = owner
        self.SubPossibilitiesOS = []
        self.OwningPossibility = None


class _FakePossList(_FakeGuidObj):
    def __init__(self, guid: str, name: str = "", flid: int = 42, owner=object()) -> None:
        super().__init__(guid, name)
        self.PossibilitiesOS = []
        self.OwningFlid = flid
        self.Owner = owner


class _FakeTarget:
    def __init__(self, possibility_lists=()) -> None:
        self.possibility_lists = list(possibility_lists)


class _FakeTargetSense:
    def __init__(self) -> None:
        self.ThesaurusItemsRC = []


class _FakeSourceSense(_FakeGuidObj):
    def __init__(self, guid: str, thesaurus_items=()) -> None:
        super().__init__(guid, "gloss")
        self.ClassName = "LexSense"
        self.Gloss = _FakeMultiString({WS_EN: "gloss"})
        self.ThesaurusItemsRC = list(thesaurus_items)


class _Ctx:
    def __init__(self) -> None:
        self._exec_skips = []
        self._closure_category = GrammarCategory.STEMS


def test_thesaurus_nomirror_reaches_exec_skips_with_throwaway_dropped():
    src_list = _FakePossList("src", name="Custom", flid=42, owner=object())
    item = _FakePossItem("item-1", name="Animal", owner=src_list)
    sense = _FakeSourceSense("sense-g", thesaurus_items=[item])
    target = _FakeTarget(possibility_lists=[])
    new_sense = _FakeTargetSense()
    ctx = _Ctx()
    throwaway: list = []
    categories._resolve_sense_thesaurus_items(
        sense, new_sense, target, {}, throwaway, tag=None, context=ctx)
    assert throwaway == []
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category == GrammarCategory.STEMS
    assert skip.source_guid == "sense-g"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "ThesaurusItemsRC" in skip.detail
    assert "no equivalent in target" in skip.detail