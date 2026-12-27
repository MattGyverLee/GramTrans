"""Issue #769: entry-ref drops reach exec_skips with throwaway dropped=[]."""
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


def test_report_dropped_entry_refs_throwaway_dropped_routes_to_exec_skips():
    a, b = _Entry("lex-a"), _Entry("lex-b", is_affix=True)
    entry = _Entry("cf-1", refs=[_SrcRef("ref-1", components=[a, b])])
    exec_skips: list = []
    ctx = _ctx(_stems_affixes_selection(picks={"cf-1", "lex-a"}), _Target({}))
    object.__setattr__(ctx, "_exec_skips", exec_skips)
    throwaway: list = []

    categories._report_dropped_entry_refs(entry, throwaway, ctx)

    assert throwaway == []
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.STEMS
    assert sk.source_guid == "cf-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "EntryRefsOS" in sk.detail
    assert "not reproduced" in sk.detail


def test_report_entry_ref_drop_direct_helper_throwaway_dropped():
    exec_skips: list = []
    ctx = types.SimpleNamespace(_exec_skips=exec_skips)
    rec = DroppedItemRecord(
        owner_kind="LexEntry",
        owner_guid="entry-g",
        owner_label="",
        field_name="EntryRefsOS",
        item_name="variant",
        item_guid="ref-g",
        reason="test loss",
    )

    categories._report_entry_ref_drop([], rec, ctx)

    assert len(exec_skips) == 1
    assert exec_skips[0].detail.startswith("EntryRefsOS ")  # canonical sink format