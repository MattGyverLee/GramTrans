"""Issue #426: EntryRefsOS drops must reach exec_skips without drop collector."""
from __future__ import annotations

import types

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    Selection,
    SkipReason,
)


class _MultiString:
    def __init__(self, text: str = "") -> None:
        self._data = {100: text} if text else {}


class _MorphType:
    def __init__(self, is_affix: bool = False) -> None:
        self.IsAffixType = is_affix


class _LexemeForm:
    def __init__(self, is_affix: bool = False) -> None:
        self.MorphTypeRA = _MorphType(is_affix)


class _Entry:
    ClassName = "LexEntry"

    def __init__(self, guid, *, is_affix=False, refs=()) -> None:
        self.guid = guid
        self.LexemeFormOA = _LexemeForm(is_affix)
        self.CitationForm = _MultiString(guid)
        self.EntryRefsOS = list(refs)


class _SrcRef:
    def __init__(self, guid, *, components=(), primaries=()) -> None:
        self.guid = guid
        self.ComponentLexemesRS = list(components)
        self.PrimaryLexemesRS = list(primaries)


class _Target:
    def __init__(self, objects=None) -> None:
        self._objects = dict(objects or {})

    def get_object_by_guid(self, guid):
        return self._objects.get(guid)


def _stems_affixes_selection(picks=None):
    leaf = {} if picks is None else {
        GrammarCategory.STEMS: frozenset(picks),
        GrammarCategory.AFFIXES: frozenset(picks),
    }
    return Selection(
        categories={
            GrammarCategory.STEMS: True,
            GrammarCategory.AFFIXES: True,
        },
        leaf_item_picks=leaf,
    )


def _ctx(selection=None, target=None):
    return types.SimpleNamespace(_selection=selection, target_handle=target)


def test_report_dropped_entry_refs_emits_drop_when_collector_wired():
    a, b = _Entry("lex-a"), _Entry("lex-b", is_affix=True)
    entry = _Entry("cf-1", refs=[_SrcRef("ref-1", components=[a, b])])
    dropped: list = []
    ctx = _ctx(_stems_affixes_selection(picks={"cf-1", "lex-a"}), _Target({}))

    categories._report_dropped_entry_refs(entry, dropped, ctx)

    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "EntryRefsOS"
    assert rec.item_guid == "ref-1"


def test_report_dropped_entry_refs_appends_skip_when_only_exec_skips_wired():
    a, b = _Entry("lex-a"), _Entry("lex-b", is_affix=True)
    entry = _Entry("cf-1", refs=[_SrcRef("ref-1", components=[a, b])])
    exec_skips: list = []
    ctx = _ctx(_stems_affixes_selection(picks={"cf-1", "lex-a"}), _Target({}))
    object.__setattr__(ctx, "_exec_skips", exec_skips)

    categories._report_dropped_entry_refs(entry, None, ctx)

    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.STEMS
    assert sk.source_guid == "cf-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "EntryRefsOS" in sk.detail
    assert "not reproduced" in sk.detail


def test_report_dropped_entry_refs_noops_without_collector_or_exec_skips():
    a, b = _Entry("lex-a"), _Entry("lex-b", is_affix=True)
    entry = _Entry("cf-1", refs=[_SrcRef("ref-1", components=[a, b])])
    ctx = _ctx(_stems_affixes_selection(picks={"cf-1", "lex-a"}), _Target({}))

    categories._report_dropped_entry_refs(entry, None, ctx)