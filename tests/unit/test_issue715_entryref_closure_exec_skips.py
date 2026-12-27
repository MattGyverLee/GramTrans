"""Issue #715: out-of-closure EntryRefsOS drops reach exec_skips with throwaway
closure-local ``dropped=[]`` (entry-closure Move path)."""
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


def _ctx(selection=None, target=None, *, category=GrammarCategory.STEMS):
    ctx = types.SimpleNamespace(
        _selection=selection, target_handle=target, _exec_skips=[])
    object.__setattr__(ctx, "_closure_category", category)
    return ctx


def test_entry_ref_drop_reaches_exec_skips_with_throwaway_dropped_list():
    a, b = _Entry("lex-a"), _Entry("lex-b", is_affix=True)
    entry = _Entry("cf-1", refs=[_SrcRef("ref-1", components=[a, b])])
    throwaway: list = []
    ctx = _ctx(_stems_affixes_selection(picks={"cf-1", "lex-a"}), _Target({}))

    categories._report_dropped_entry_refs(entry, throwaway, ctx)

    assert throwaway == []
    assert len(ctx._exec_skips) == 1
    sk = ctx._exec_skips[0]
    assert sk.category is GrammarCategory.STEMS
    assert sk.source_guid == "cf-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "EntryRefsOS" in sk.detail
    assert "not reproduced" in sk.detail


def test_entry_ref_drop_still_appends_local_dropped_without_exec_skips():
    a, b = _Entry("lex-a"), _Entry("lex-b", is_affix=True)
    entry = _Entry("cf-1", refs=[_SrcRef("ref-1", components=[a, b])])
    dropped: list = []
    ctx = types.SimpleNamespace(
        _selection=_stems_affixes_selection(picks={"cf-1", "lex-a"}),
        target_handle=_Target({}),
    )

    categories._report_dropped_entry_refs(entry, dropped, ctx)

    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "EntryRefsOS"